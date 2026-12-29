"""Cancellation, order, restart recovery and the published contract."""

import threading

import pytest
from dub_api import db as m
from dub_api.app import create_app


@pytest.fixture
def gate(pipeline, monkeypatch):
    """Hold the pipeline at its first spoken sentence until the test lets it go."""

    class Gate:
        reached, release = threading.Event(), threading.Event()

    engine = pipeline._engine("tts")
    speak = engine.synthesize

    def held(*args, **kw):
        Gate.reached.set()
        assert Gate.release.wait(20)
        return speak(*args, **kw)

    monkeypatch.setattr(engine, "synthesize", held)
    yield Gate
    Gate.release.set()


def test_cancel_running_and_queued_jobs(api, profile, gate):
    first = api.upload(profile, languages=["en", "ja"]).json()
    second = api.upload(profile).json()
    assert gate.reached.wait(20)
    running = api.get(f"/api/projects/{first['id']}").json()
    assert running["status"] == "dubbing" and running["job"]["lang"] == "en"
    assert 0 < running["job"]["progress"] < 1
    assert [x["status"] for x in running["languages"]] == ["running", "pending"]
    assert api.get(f"/api/projects/{second['id']}").json()["status"] == "queued"
    active = api.get("/api/jobs", params={"active": True, "project_id": first["id"]}).json()
    assert [j["id"] for j in active] == [first["job"]["id"]]

    # Files in use cannot be deleted.
    for url in (f"/api/projects/{first['id']}", f"/api/profiles/{profile['id']}"):
        busy = api.delete(url)
        assert (busy.status_code, busy.json()["code"]) == (409, "busy")

    stopped = api.post(f"/api/jobs/{second['job']['id']}/cancel").json()
    assert stopped["status"] == "canceled"
    asked = api.post(f"/api/jobs/{first['job']['id']}/cancel").json()
    assert asked["status"] == "running" and asked["cancel_requested"]
    gate.release.set()
    api.wait(first["job"], "canceled")
    project = api.get(f"/api/projects/{first['id']}").json()
    assert project["status"] == "canceled"
    assert {x["status"] for x in project["languages"]} == {"canceled"}
    again = api.post(f"/api/jobs/{first['job']['id']}/cancel")
    assert again.json()["code"] == "not_active"

    job = api.post(f"/api/projects/{first['id']}/dub", json={"languages": ["ja"]}).json()
    api.wait(job)


def test_finished_language_is_usable_while_others_run(api, profile, pipeline, monkeypatch):
    engine = pipeline._engine("translation")
    translate, reached, release = engine.translate, threading.Event(), threading.Event()

    def held(segments, lang, budgets):
        if lang == "ja":
            reached.set()
            assert release.wait(20)
        return translate(segments, lang, budgets)

    monkeypatch.setattr(engine, "translate", held)
    project = api.upload(profile, languages=["en", "ja"]).json()
    try:
        assert reached.wait(20)
        base = f"/api/projects/{project['id']}/languages"
        assert api.get(api.get(f"{base}/en/result").json()["audio_url"]).status_code == 200
        waiting = api.get(f"{base}/ja/segments").json()
        assert waiting and waiting[0]["translation"] is None
        render = api.post(f"{base}/en/render").json()
        assert api.post(f"{base}/en/render").json()["id"] == render["id"]
    finally:
        release.set()
    api.wait(render)


def test_edit_during_regeneration_is_kept(api, profile, gate):
    gate.release.set()
    project = api.make_project(profile)
    base = f"/api/projects/{project['id']}/languages/en/segments"
    gate.reached.clear(), gate.release.clear()
    job = api.post(f"{base}/1/regenerate").json()
    assert gate.reached.wait(20)
    api.patch(f"{base}/1", json={"text": "Newer text"})
    gate.release.set()
    api.wait(job)
    segment = api.get(base).json()[1]
    assert segment["translation"]["text"] == "Newer text" and segment["stale"]


def test_requests_survive_a_render_that_replaces_the_files(api, profile, monkeypatch):
    """A request reads the version from the database first and opens its files later."""
    project = api.make_project(profile)
    base = f"/api/projects/{project['id']}/languages/en"
    output, rendered = api.context.storage.output, []

    def slow(*args):
        if not rendered and threading.current_thread().name != "dub-worker":
            rendered.append(True)
            api.wait(api.post(f"{base}/render").json())
        return output(*args)

    monkeypatch.setattr(api.context.storage, "output", slow)
    for path in ("result", "audio", "files/mp3"):
        rendered.clear()
        assert api.get(f"{base}/{path}").status_code == 200, path
        assert rendered


def test_stop_and_start(settings, pipeline, audio, gate, api_class):
    with api_class(create_app(settings, pipeline), audio) as api:
        profile = api.make_profile()
        running = api.upload(profile).json()
        queued = api.upload(profile).json()
        assert gate.reached.wait(20)
        with pytest.raises(RuntimeError, match="already using"):
            with api_class(create_app(settings, pipeline), audio):
                pass
        threading.Timer(0.3, gate.release.set).start()
    with api_class(create_app(settings, pipeline), audio) as api:
        for project in (running, queued):
            api.wait(project["job"])
            state = api.get(f"/api/projects/{project['id']}").json()
            assert state["languages"][0]["status"] == "ready"


def test_recovery_after_a_crash(settings, pipeline, audio, api_class):
    with api_class(create_app(settings, pipeline), audio) as api:
        profile = api.make_profile()
        projects = [api.make_project(profile) for _ in range(3)]
    engine, sessions = m.open_database(settings.db_url)
    with sessions.begin() as s:
        for project, attempts, cancel in zip(projects, (1, 2, 1), (0, 0, 1), strict=True):
            job = s.get(m.Job, project["job"]["id"])
            job.status, job.attempts, job.cancel_requested = "running", attempts, bool(cancel)
            s.get(m.ProjectLanguage, (project["id"], "en")).status = "running"
    engine.dispose()
    with api_class(create_app(settings, pipeline), audio) as api:
        api.wait(projects[0]["job"])
        api.wait(projects[2]["job"], "canceled")
        failed = api.wait(projects[1]["job"], "failed")
        assert failed["error"]["code"] == "interrupted"
        state = api.get(f"/api/projects/{projects[1]['id']}").json()
        assert state["status"] == "failed" and state["languages"][0]["status"] == "failed"


def test_openapi_file_is_current(script):
    export = script("export_openapi")
    assert export.OUT.read_text(encoding="utf-8") == export.render(), (
        "Run: uv run python scripts/export_openapi.py"
    )
