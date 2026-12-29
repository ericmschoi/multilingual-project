"""Compare synthesis engines on fixed Korean references and translations.

uv run python -m dub_eval.benchmark synth VoxCPM2
uv run python -m dub_eval.benchmark score --out eval/baselines/tts-benchmark.json
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import soundfile as sf

from . import metrics
from .signal import resample
from .types import SegmentMetrics

ROOT = Path(__file__).resolve().parents[3]
CASES = ROOT / "eval" / "cases" / "tts.json"
WORK = ROOT / "data" / "benchmark"
LANGS = ("en", "ja", "zh", "fr")


def references() -> list[dict]:
    """Write each case's source sentence as a clip and return the cases."""
    cases = json.loads(CASES.read_text())
    for case in cases:
        folder = ROOT / "data" / "public" / f"spk{case['speaker']}"
        span = json.loads((folder / "source.json").read_text())[case["segment"]]
        audio, sr = sf.read(folder / "source.wav", dtype="float32")
        case["reference"] = WORK / "refs" / f"{case['speaker']}_{case['segment']}.wav"
        case["reference"].parent.mkdir(parents=True, exist_ok=True)
        sf.write(case["reference"], audio[int(span["start"] * sr) : int(span["end"] * sr)], sr)
        case["reference_text"] = span["text"]
    return cases


def synth(engine_name: str, accent: str) -> None:
    from dub.engines import tts
    from dub.types import Accent, Lang

    label = engine_name if accent == "native" else f"{engine_name}+{accent}"
    engine, folder, timing = getattr(tts, engine_name)(), WORK / label, {}
    folder.mkdir(parents=True, exist_ok=True)
    for case in references():
        for lang in LANGS:
            start = time.perf_counter()
            audio = engine.synthesize(
                case[lang],
                Lang(lang),
                case["reference"],
                case["reference_text"],
                seed=1,
                accent=Accent(accent),
            )
            name = f"{case['speaker']}_{case['segment']}_{lang}"
            timing[name] = time.perf_counter() - start
            sf.write(folder / f"{name}.wav", audio, engine.sample_rate)
            print(label, name, f"{timing[name]:.1f}s", flush=True)
    (folder / "timing.json").write_text(json.dumps(timing))


def score(out: Path, only: list[str]) -> None:
    from dub.engines.judge import Judge
    from dub.engines.speech import WhisperMLX

    judge, asr, cases = Judge(), WhisperMLX(), references()
    report = json.loads(out.read_text()) if only and out.exists() else {}
    profile = {}
    for speaker in {c["speaker"] for c in cases}:
        audio, sr = sf.read(ROOT / f"data/public/spk{speaker}/profile.wav", dtype="float32")
        profile[speaker] = judge.embed(audio, sr)
    for folder in sorted(p.parent for p in WORK.glob("*/timing.json")):
        if only and folder.name not in only:
            continue
        timing = json.loads((folder / "timing.json").read_text())
        rows: dict[str, list[SegmentMetrics]] = {lang: [] for lang in LANGS}
        speed: dict[str, list[float]] = {lang: [] for lang in LANGS}
        for case in cases:
            source, source_sr = sf.read(case["reference"], dtype="float32")
            for lang in LANGS:
                name = f"{case['speaker']}_{case['segment']}_{lang}"
                audio, sr = sf.read(folder / f"{name}.wav", dtype="float32")
                m = metrics.signal_metrics(source, source_sr, audio, sr)
                if len(audio):
                    heard = "".join(
                        w.text for w in asr.transcribe(resample(audio, sr, 16000), 16000, lang)
                    )
                    m.error_rate = metrics.error_rate(case[lang], heard, lang)
                    m.mos = judge.mos(audio, sr)
                    m.speaker_similarity = float(judge.embed(audio, sr) @ profile[case["speaker"]])
                    speed[lang].append(timing[name] / (len(audio) / sr))
                rows[lang].append(m)
        report[folder.name] = {
            lang: {
                **{
                    k: None if v is None else round(v, 3)
                    for k, v in metrics.mean_metrics(rows[lang]).model_dump().items()
                },
                "candidate_score": round(
                    float(np.mean([metrics.candidate_score(m) for m in rows[lang]])), 3
                ),
                "real_time_factor": round(float(np.median(speed[lang] or [0])), 2),
            }
            for lang in LANGS
        }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("synth")
    one.add_argument("engine")
    one.add_argument("--accent", default="native")
    two = commands.add_parser("score")
    two.add_argument("--out", type=Path, required=True)
    two.add_argument("only", nargs="*", help="Update only these result folders")
    args = parser.parse_args()
    if args.command == "synth":
        synth(args.engine, args.accent)
    else:
        score(args.out, args.only)
