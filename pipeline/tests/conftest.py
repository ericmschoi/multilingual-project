from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from dub.config import load_config
from dub.pipeline import Pipeline
from dub.testing import tone

SR = 48000
FAKE = Path(__file__).parents[1] / "config" / "fake.yaml"


def speech(hz=140.0, sentences=3, seconds=2.4, gap=0.8):
    quiet = np.random.default_rng(0).normal(0, 2e-4, int(gap * SR)).astype(np.float32)
    parts = [quiet]
    for i in range(sentences):
        parts += [tone(seconds, SR, hz, seed=i), quiet]
    return np.concatenate(parts)


@pytest.fixture
def pipeline():
    return Pipeline(load_config(FAKE))


@pytest.fixture
def media(tmp_path):
    path = tmp_path / "input.wav"
    sf.write(path, speech(), SR)
    return path


@pytest.fixture
def profile_dir(tmp_path, pipeline):
    path = tmp_path / "voice.wav"
    sf.write(path, speech(sentences=6), SR)
    pipeline.build_profile([path], tmp_path / "profile")
    return tmp_path / "profile"
