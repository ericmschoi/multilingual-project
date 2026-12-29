import io

import numpy as np
import pytest
import soundfile as sf

SAID = "오늘은 정말 좋은 날입니다."  # what the fake recognizer hears in every tone


def test_full_flow(api, audio, tmp_path, ffmpeg):
    assert api.get("/api/consent").json()["statement"] == SAID
    profile = api.make_profile()
    assert profile["status"] == "ready" and not profile["is_demo"]
    assert profile["consent_match"] == 1
    assert api.get(profile["audio_url"]).status_code == 200

    video = tmp_path / "in.mp4"
    ffmpeg("-f", "lavfi", "-i", "color=s=160x90:r=10", "-i", audio["input"], "-shortest", video)
    project = api.make_project(
        profile, media=video.read_bytes(), filename="내 발표.mp4", languages=["en", "ja"]
    )
    assert project["status"] == "ready" and project["has_video"]
    assert project["name"] == "내 발표"
    assert [x["status"] for x in project["languages"]] == ["ready", "ready"]
    assert api.get(project["source_audio_url"]).status_code == 200

    base = f"/api/projects/{project['id']}/languages/en"
    segments = api.get(f"{base}/segments").json()
    assert [x["source_text"] for x in segments] == [SAID, SAID]
    first = segments[0]
    assert first["words"] and "emphasized" in first["words"][0]
    assert first["prosody"]["loudness_db"]
    assert first["translation"]["text"] == "Today is a really good day."
    assert first["selected"] == first["candidates"][0]["id"] and not first["stale"]
    assert api.get(first["source_audio_url"]).status_code == 200
    assert api.get(first["candidates"][1]["audio_url"]).status_code == 200

    # edit
    edit = {"text": "A much\n\nlonger line than before, really.", "emphasis": ["longer"]}
    edited = api.patch(f"{base}/segments/0", json=edit).json()
    assert edited["stale"] and edited["translation"]["text"].startswith("A much longer")
    assert edited["translation"]["emphasis"] == ["longer"]
    assert edited["translation"]["length_ratio"] > first["translation"]["length_ratio"]
    assert edited["candidates"] == first["candidates"]

    # regenerate
    job = api.post(f"{base}/segments/0/regenerate")
    assert job.status_code == 202
    api.wait(job.json())
    fresh = api.get(f"{base}/segments").json()[0]
    assert not fresh["stale"] and len(fresh["candidates"]) == 2
    assert {c["id"] for c in fresh["candidates"]}.isdisjoint(c["id"] for c in first["candidates"])

    # select
    pick = fresh["candidates"][1]["id"]
    chosen = api.post(f"{base}/segments/0/select", json={"candidate_id": pick}).json()
    assert chosen["selected"] == pick
    before = api.get(f"{base}/result").json()
    assert before["needs_render"]
    old_srt = next(d for d in before["downloads"] if d["kind"] == "srt")
    assert "longer" not in api.get(old_srt["url"]).text

    # render and download
    api.wait(api.post(f"{base}/render").json())
    report = api.get(f"{base}/result").json()
    assert not report["needs_render"] and report["audio_url"] != before["audio_url"]
    assert 0 <= report["fit"]["score"] <= 100
    assert report["segments"][0]["translation"] == edited["translation"]["text"]
    assert report["segments"][0]["score"] == fresh["candidates"][1]["score"]
    files = {d["kind"]: d for d in report["downloads"]}
    assert set(files) == {"wav", "mp3", "srt", "mp4"}
    for kind, item in files.items():
        got = api.get(item["url"])
        assert len(got.content) == item["size"] > 0
        assert "attachment" in got.headers["content-disposition"]
        assert item["file_name"] == f"내 발표_en.{kind}"
    assert "A much longer line" in api.get(files["srt"]["url"]).text
    sound, rate = sf.read(io.BytesIO(api.get(report["audio_url"]).content))
    assert np.abs(sound).max() > 0.05
    assert len(sound) / rate == pytest.approx(project["duration"], abs=0.1)

    # the other language was not touched
    other = api.get(f"/api/projects/{project['id']}/languages/ja/result").json()
    assert not other["needs_render"]

    folder = api.context.storage.project(project["id"])
    # The previous files stay for requests that are still reading them; older ones are removed.
    assert len(list((folder / "output" / "en").iterdir())) == 2
    api.wait(api.post(f"{base}/render").json())
    assert len(list((folder / "output" / "en").iterdir())) == 2
    assert api.delete(f"/api/projects/{project['id']}").status_code == 204
    assert not folder.exists() and api.get("/api/projects").json() == []


@pytest.mark.parametrize("kind", ["webm", "mp4"])
def test_browser_recordings(api, audio, tmp_path, ffmpeg, kind):
    """MediaRecorder output: Opus in WebM without a duration, or AAC in MP4."""
    codec = ["-c:a", "libopus", "-live", "1"] if kind == "webm" else ["-c:a", "aac"]
    files = []
    for field, name in (("consent", "consent"), ("recordings", "voice")):
        path = tmp_path / f"{name}.{kind}"
        ffmpeg("-i", audio[name], *codec, path)
        # Browsers send recordings as "blob", without an extension.
        files.append((field, ("blob", path.read_bytes(), f"audio/{kind};codecs=x")))
    made = api.post("/api/profiles", files=files)
    assert made.status_code == 202, made.text
    api.wait(made.json()["job"])


def test_add_a_language_later(api, profile):
    project = api.make_project(profile, languages=["en", "en"])
    url = f"/api/projects/{project['id']}"
    assert [x["lang"] for x in project["languages"]] == ["en"]
    assert api.post(f"{url}/dub", json={"languages": ["en"]}).json()["code"] == "already_dubbed"
    api.wait(api.post(f"{url}/dub", json={"languages": ["fr"]}).json())
    assert [x["status"] for x in api.get(url).json()["languages"]] == ["ready", "ready"]
    assert len(api.get(f"{url}/languages/fr/segments").json()) == 2


def test_one_failed_language_keeps_the_others(api, profile, pipeline, monkeypatch):
    engine = pipeline._engine("translation")
    translate = engine.translate

    def broken(segments, lang, budgets):
        if lang == "ja":
            raise ValueError("secret detail")
        return translate(segments, lang, budgets)

    monkeypatch.setattr(engine, "translate", broken)
    project = api.make_project(profile, languages=["ja", "en"], status="failed")
    assert project["status"] == "ready"
    ja, en = project["languages"]
    assert ja["status"] == "failed" and ja["error"]["code"] == "internal_error"
    assert "secret" not in str(project)
    assert en["status"] == "ready"

    monkeypatch.setattr(engine, "translate", translate)
    job = api.post(f"/api/projects/{project['id']}/dub", json={"languages": ["ja"]}).json()
    api.wait(job)
