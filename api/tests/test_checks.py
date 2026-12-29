"""Refused input: voices, files, requests from elsewhere and paths."""

import pytest
from dub.types import DubError
from dub_api.demo import register_demo_profile
from dub_api.storage import display_name, inside, title_from


def error(response):
    body = response.json()
    assert set(body) == {"code", "message"} and body["message"]
    return response.status_code, body["code"]


# --- voices ------------------------------------------------------------------------


def test_other_voice_is_not_dubbed(api, profile):
    project = api.make_project(profile, media="other", status="failed")
    assert project["status"] == "failed" and project["error"]["code"] == "voice_mismatch"
    assert project["languages"][0]["error"]["code"] == "voice_mismatch"
    base = f"/api/projects/{project['id']}/languages/en"
    assert api.get(f"{base}/segments").json() == []
    assert error(api.get(f"{base}/result")) == (409, "not_ready")
    assert not list(api.context.storage.project(project["id"]).glob("output/*"))


def test_consent_from_another_voice(api):
    made = api.make_profile(consent="other_consent", status="failed")
    assert made["status"] == "failed" and made["error"]["code"] == "voice_mismatch"
    assert not api.context.storage.profile(made["id"]).exists()
    assert error(api.upload(made)) == (409, "profile_not_ready")
    assert error(api.get(f"/api/profiles/{made['id']}/audio")) == (409, "not_ready")


def test_consent_with_other_words(api):
    api.context.worker.consent_statement = "제 목소리의 합성에 동의합니다."
    assert api.make_profile(status="failed")["error"]["code"] == "consent_mismatch"


def test_short_voice_recording(api):
    made = api.make_profile(recordings=["consent"], status="failed")
    assert made["error"]["code"] == "too_short"


def test_demo_profile(api, profile, settings, tmp_path):
    voice = api.context.storage.voice(profile["id"])
    demo = register_demo_profile(voice, "Demo", settings)
    assert register_demo_profile(voice, "Demo", settings) == demo
    shown = api.get(f"/api/profiles/{demo}").json()
    assert shown["is_demo"] and shown["status"] == "ready" and shown["consent_match"] is None
    assert api.make_project(shown)["status"] == "ready"
    with pytest.raises(DubError):
        register_demo_profile(tmp_path, "Nothing here", settings)


def test_delete_profile_keeps_results(api):
    profile = api.make_profile()
    project = api.make_project(profile)
    assert api.delete(f"/api/profiles/{profile['id']}").status_code == 204
    assert not api.context.storage.profile(profile["id"]).exists()
    assert api.get("/api/profiles").json() == []
    url = f"/api/projects/{project['id']}"
    assert api.get(url).json()["profile_id"] is None
    regenerate = api.post(f"{url}/languages/en/segments/0/regenerate")
    assert error(regenerate) == (409, "no_profile")
    api.wait(api.post(f"{url}/languages/en/render").json())


# --- files -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "content", "expected"),
    [
        ("a.wav", b"", (422, "empty_file")),
        ("a.mp4", b"this is not a video", (422, "bad_audio")),
        ("a.txt", b"hello", (415, "unsupported_type")),
        ("a", b"hello", (415, "unsupported_type")),
        # A playlist could make ffmpeg open other local files.
        ("a.mp4", b"#EXTM3U\n#EXTINF:1,\nfile:///etc/hosts\n", (422, "bad_audio")),
        ("a.wav", b"ffconcat version 1.0\nfile /etc/hosts\n", (422, "bad_audio")),
    ],
)
def test_refused_uploads(api, profile, name, content, expected):
    assert error(api.upload(profile, media=content, filename=name)) == expected
    assert api.get("/api/projects").json() == []
    assert not list((api.context.storage.root / "projects").glob("*"))


def test_silence(api, profile):
    project = api.make_project(profile, media="silence", status="failed")
    assert project["error"]["code"] == "no_speech"


def test_size_limit(api, profile, settings):
    settings.max_upload_bytes = 1000
    assert error(api.upload(profile, media=b"0" * 2_000_000)) == (413, "too_large")

    def chunks():  # no Content-Length
        yield b'--x\r\nContent-Disposition: form-data; name="media"; filename="a.wav"\r\n\r\n'
        for _ in range(20):
            yield b"0" * 100_000

    headers = {"Content-Type": "multipart/form-data; boundary=x"}
    refused = api.post("/api/projects", content=chunks(), headers=headers)
    assert error(refused) == (413, "too_large")


def test_length_limit(api, profile, pipeline):
    pipeline.settings.max_input_seconds = 2
    assert error(api.upload(profile)) == (422, "too_long")


@pytest.mark.parametrize(
    "filename", ["../../../evil.wav", "/etc/evil.wav", "..\\..\\evil.wav", "%2e%2e%2fevil.wav"]
)
def test_client_file_names_are_not_paths(api, profile, filename):
    made = api.upload(profile, filename=filename)
    assert made.status_code == 202
    name = made.json()["name"]
    assert "/" not in name and "\\" not in name and name.endswith("evil")
    folder = api.context.storage.project(made.json()["id"])
    assert (folder / "source.wav").is_file()
    assert not list(api.context.storage.root.rglob("*evil*"))


def test_path_traversal(api, profile, tmp_path):
    project = api.make_project(profile)
    base = f"/api/projects/{project['id']}/languages/en"
    for url in [
        "/api/profiles/..%2F..%2Fapp.db/audio",
        "/api/projects/..%2F..%2F/source",
        f"{base}/segments/0/candidates/..%2F..%2Fanalysis.json/audio",
        f"{base}/files/..%2F..%2Fsource.wav",
        f"/api/projects/{project['id']}/segments/..%2F0/source",
    ]:
        assert error(api.get(url))[0] in (404, 422), url
    (tmp_path / "secret").write_text("x")
    (tmp_path / "folder").mkdir()
    with pytest.raises(Exception, match="does not exist"):
        inside(tmp_path / "folder", "../secret", "file")


def test_names():
    assert title_from("C:\\talks\\My: talk?.mov") == "My talk"
    assert title_from("..") == title_from(None) == "Untitled"
    assert display_name("a\r\nSet-Cookie: x", "") == "a Set-Cookie x"


# --- requests ----------------------------------------------------------------------


def test_only_local_pages_may_change_things(api, profile):
    url = f"/api/profiles/{profile['id']}"
    for headers in [
        {"Origin": "https://evil.example"},
        {"Origin": "null"},
        {"Origin": "http://localhost:3001"},
        {"Sec-Fetch-Site": "cross-site"},
    ]:
        assert error(api.delete(url, headers=headers)) == (403, "forbidden_origin")
    rebound = api.get("/api/profiles", headers={"Host": "evil.example:8000"})
    assert error(rebound) == (403, "forbidden_host")
    page = {"Origin": "http://localhost:3000"}
    shown = api.get(url, headers=page)
    assert shown.headers["access-control-allow-origin"] == page["Origin"]
    other = api.get(url, headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in other.headers
    assert api.delete(url, headers=page).status_code == 204


def test_errors_have_one_shape(api, profile, monkeypatch):
    assert error(api.get("/nothing")) == (404, "not_found")
    assert error(api.get("/api/projects/none")) == (404, "not_found")
    assert error(api.get("/api/jobs/none")) == (404, "not_found")
    assert error(api.put("/api/projects")) == (405, "method_not_allowed")
    assert error(api.post("/api/projects")) == (422, "invalid_request")
    assert error(api.upload(profile, languages=["ko"])) == (422, "invalid_request")
    assert error(api.upload({"id": "none"})) == (404, "not_found")
    monkeypatch.setattr("dub_api.views.project", lambda *_: 1 / 0)
    broken = api.upload(profile)
    assert error(broken) == (500, "internal_error") and "zero" not in broken.text


def test_segment_requests_are_checked(api, profile):
    project = api.make_project(profile)
    base = f"/api/projects/{project['id']}/languages/en"
    segment = f"{base}/segments/0"
    for body in ({}, {"text": "  "}, {"text": "x" * 1001}):
        assert error(api.patch(segment, json=body)) == (422, "invalid_request")
    assert error(api.patch(segment, json={"emphasis": ["zebra"]})) == (422, "bad_emphasis")
    choice = {"candidate_id": "none"}
    assert error(api.post(f"{segment}/select", json=choice)) == (404, "not_found")
    assert error(api.post(f"{base}/segments/99/regenerate")) == (404, "not_found")
    assert error(api.get(f"{base}/files/mp4")) == (404, "not_found")
    ja = f"/api/projects/{project['id']}/languages/ja/render"
    assert error(api.post(ja)) == (404, "not_found")

    for number in (-1, 2**63, int("9" * 300)):
        wrong = f"{base}/segments/{number}"
        assert error(api.patch(wrong, json={"text": "x"})) == (404, "not_found")
        assert error(api.post(f"{wrong}/regenerate")) == (404, "not_found")
        source = f"/api/projects/{project['id']}/segments/{number}/source"
        assert error(api.get(source)) == (404, "not_found")

    original = api.get(f"{base}/segments").json()[0]
    assert api.patch(segment, json={"text": "Other"}).json()["stale"]
    undone = api.patch(segment, json={"text": original["translation"]["text"]}).json()
    assert not undone["stale"]


def test_range_requests(api, profile):
    project = api.make_project(profile)
    base = f"/api/projects/{project['id']}/languages/en"
    segment = api.get(f"{base}/segments").json()[0]
    urls = [
        project["source_audio_url"],
        segment["source_audio_url"],
        segment["candidates"][0]["audio_url"],
        api.get(f"{base}/result").json()["audio_url"],
        profile["audio_url"],
    ]
    for url in urls:
        whole = api.get(url)
        assert whole.status_code == 200 and whole.headers["accept-ranges"] == "bytes"
        assert whole.headers["content-type"].startswith("audio/")
        size = len(whole.content)
        part = api.get(url, headers={"Range": "bytes=100-199"})
        assert part.status_code == 206 and part.content == whole.content[100:200]
        assert part.headers["content-range"] == f"bytes 100-199/{size}"
        tail = api.get(url, headers={"Range": f"bytes={size - 10}-"})
        assert tail.content == whole.content[-10:]
        assert api.get(url, headers={"Range": f"bytes={size + 5}-"}).status_code == 416
