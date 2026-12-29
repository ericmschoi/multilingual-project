"""Prepare a first run: download the models, build public samples and register demo voices.

Usage: uv run python scripts/setup_demo.py
"""

from __future__ import annotations

import shutil
from pathlib import Path

import fetch_samples
from dub.pipeline import Pipeline
from dub.types import Progress
from dub_api.demo import register_demo_profile
from huggingface_hub import snapshot_download

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "data" / "demo"
VOICES = {"121": "Demo voice A (Zeroth-Korean)", "149": "Demo voice B (Zeroth-Korean)"}


def download_models(pipeline: Pipeline) -> None:
    """Fetch the weights now, so that the first dub does not wait for them."""
    for name in ("asr", "translation", "tts"):
        model = getattr(pipeline.config, name).args.get("model")
        if model:
            print(f"Model: {model}", flush=True)
            snapshot_download(model)


def show(p: Progress) -> None:
    print(f"  {p.fraction:4.0%} {p.message}", flush=True)


def main() -> None:
    pipeline = Pipeline()
    download_models(pipeline)
    if not all((ROOT / f"data/public/spk{s}/source.mp4").exists() for s in VOICES):
        fetch_samples.main()
    for speaker, name in VOICES.items():
        profile = DEMO / f"voice-{speaker}"
        if not (profile / "profile.json").exists():
            print(name, flush=True)
            source = ROOT / f"data/public/spk{speaker}"
            pipeline.build_profile([source / "profile.wav"], profile, show)
            shutil.copy(source / "source.mp4", DEMO / f"sample-{speaker}.mp4")
        register_demo_profile(profile, name)
    pipeline.close()
    print(f"Sample videos: {DEMO.relative_to(ROOT)}/sample-*.mp4")


if __name__ == "__main__":
    main()
