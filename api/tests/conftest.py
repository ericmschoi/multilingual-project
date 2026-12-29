import importlib.util
import subprocess
import time
from pathlib import Path

import pytest
import soundfile as sf
from dub.config import load_config
from dub.pipeline import Pipeline
from dub_api.app import create_app
from dub_api.demo import register_demo_profile
from dub_api.settings import Settings
from fastapi.testclient import TestClient

ROOT = Path(__file__).parents[2]
SAID = "오늘은 정말 좋은 날입니다."  # what the fake recognizer hears in every tone


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="session")
def audio(tmp_path_factory):
    """Paths of test recordings by name."""
    speech = load_script("fake_recordings").speech
    folder = tmp_path_factory.mktemp("audio")
    clips = {
        "consent": speech(sentences=1),
        "voice": speech(sentences=5),
        "input": speech(sentences=2),
        "other": speech(hz=300, sentences=2),
        "other_consent": speech(hz=300, sentences=1),
        "silence": speech(sentences=1) * 0,
    }
    paths = {}
    for name, clip in clips.items():
        paths[name] = folder / f"{name}.wav"
        sf.write(paths[name], clip, 48000)
    return paths


@pytest.fixture(scope="session")
def ffmpeg():
    def run(*args):
        subprocess.run(["ffmpeg", "-y", "-v", "error", *map(str, args)], check=True)

    return run


class Api(TestClient):
    """The test client plus the steps that most tests need."""

    def __init__(self, app, audio):
        super().__init__(app, base_url="http://127.0.0.1:8000")
        self.audio = audio

    @property
    def context(self):
        return self.app.state.context

    def wait(self, job, status="succeeded", timeout=30):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            now = self.get(f"/api/jobs/{job['id']}").json()
            if now["status"] not in ("queued", "running"):
                assert now["status"] == status, now
                return now
            time.sleep(0.02)
        raise AssertionError(f"Timed out: {now}")

    def make_profile(self, consent="consent", recordings=("voice",), status="succeeded"):
        files = [("consent", ("c.wav", self.audio[consent].read_bytes()))]
        files += [("recordings", (f"{r}.wav", self.audio[r].read_bytes())) for r in recordings]
        made = self.post("/api/profiles", files=files, data={"name": "Me"})
        assert made.status_code == 202, made.text
        self.wait(made.json()["job"], status)
        return self.get(f"/api/profiles/{made.json()['id']}").json()

    def upload(self, profile, media="input", languages=("en",), filename="My talk.wav", **data):
        content = media if isinstance(media, bytes) else self.audio[media].read_bytes()
        return self.post(
            "/api/projects",
            files={"media": (filename, content)},
            data={"languages": list(languages), "profile_id": profile["id"], **data},
        )

    def make_project(self, profile, status="succeeded", **kw):
        made = self.upload(profile, **kw)
        assert made.status_code == 202, made.text
        self.wait(made.json()["job"], status)
        return self.get(f"/api/projects/{made.json()['id']}").json()


@pytest.fixture
def settings(tmp_path):
    return Settings(data_dir=tmp_path / "data", consent_statement=SAID)


@pytest.fixture
def pipeline():
    config = load_config(ROOT / "pipeline" / "config" / "fake.yaml")
    config.settings.candidates = 2
    return Pipeline(config)


@pytest.fixture
def api(settings, pipeline, audio):
    with Api(create_app(settings, pipeline), audio) as client:
        yield client


@pytest.fixture(scope="session")
def voice(audio, tmp_path_factory):
    folder = tmp_path_factory.mktemp("voice")
    pipeline = Pipeline(load_config(ROOT / "pipeline" / "config" / "fake.yaml"))
    pipeline.build_profile([audio["voice"]], folder)
    return folder


@pytest.fixture
def profile(api, voice, settings):
    """A ready profile, without running its job again in every test."""
    made = register_demo_profile(voice, "Me", settings)
    return api.get(f"/api/profiles/{made}").json()


@pytest.fixture
def api_class():
    return Api


@pytest.fixture
def script():
    return load_script
