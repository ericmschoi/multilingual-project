"""Run the real pipeline on the golden samples and record its metrics.

uv run python -m dub_eval.golden --out eval/results/latest.json
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import soundfile as sf

from . import metrics

ROOT = Path(__file__).resolve().parents[3]
WORK = ROOT / "data" / "golden"
SPEAKERS = ("121", "149")
SENTENCES = 3


def measure(out: Path, langs: list[str], config: Path | None) -> dict:
    from dub.config import load_config
    from dub.pipeline import Pipeline
    from dub.types import Lang

    pipeline = Pipeline(load_config(config))
    rows: dict[str, list] = {lang: [] for lang in langs}
    seconds: dict[str, float] = {"analyze": 0.0} | {lang: 0.0 for lang in langs}
    total = 0.0
    for speaker in SPEAKERS:
        folder, job = ROOT / f"data/public/spk{speaker}", WORK / speaker
        if not (job / "profile" / "profile.json").exists():
            pipeline.build_profile([folder / "profile.wav"], job / "profile")
        audio, sr = sf.read(folder / "source.wav", dtype="float32")
        end = json.loads((folder / "source.json").read_text())[SENTENCES - 1]["end"]
        job.mkdir(parents=True, exist_ok=True)
        sf.write(job / "input.wav", audio[: int((end + 0.4) * sr)], sr)
        total += end + 0.4
        start = time.perf_counter()
        pipeline.analyze(job / "input.wav", job / "out", job / "profile")
        seconds["analyze"] += time.perf_counter() - start
        for lang in langs:
            start = time.perf_counter()
            result = pipeline.dub(job / "out", job / "profile", Lang(lang))
            seconds[lang] += time.perf_counter() - start
            rows[lang] += [d.chosen.metrics for d in result.segments if d.chosen]
            print(speaker, lang, f"{seconds[lang]:.0f}s", flush=True)
    report = {
        "source_seconds": round(total, 1),
        "processing_seconds": {k: round(v, 1) for k, v in seconds.items()},
        "languages": {
            lang: {
                k: None if v is None else round(v, 3)
                for k, v in metrics.mean_metrics(rows[lang]).model_dump().items()
            }
            for lang in langs
        },
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--langs", default="en,ja,zh,fr")
    parser.add_argument("--config", type=Path)
    args = parser.parse_args()
    print(json.dumps(measure(args.out, args.langs.split(","), args.config), indent=1))
