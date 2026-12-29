"""Download public Korean speech and build single-speaker development samples.

Usage: uv run python scripts/fetch_samples.py
"""

from __future__ import annotations

import io
import json
import subprocess
import urllib.request
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import soundfile as sf

URL = (
    "https://huggingface.co/datasets/kresnik/zeroth_korean/resolve/main/"
    "data/test-00000-of-00001.parquet"
)
ROOT = Path(__file__).resolve().parents[1] / "data" / "public"
GAPS = (0.45, 0.7, 0.55, 0.9, 0.5)


def join(clips: list[np.ndarray], sr: int) -> tuple[np.ndarray, list[tuple[float, float]]]:
    """Join clips with low-level noise gaps; return audio and clip boundaries in seconds."""
    rng = np.random.default_rng(0)
    parts, spans, position = [], [], 0
    for i, clip in enumerate(clips):
        parts.append(clip)
        spans.append((position / sr, (position + len(clip)) / sr))
        floor = np.sqrt(np.percentile(clip**2, 5)) + 1e-5
        gap = rng.normal(0, floor, int(GAPS[i % len(GAPS)] * sr)).astype(np.float32)
        parts.append(gap)
        position += len(clip) + len(gap)
    return np.concatenate(parts), spans


def main() -> None:
    parquet = ROOT / "zeroth" / "test.parquet"
    if not parquet.exists():
        parquet.parent.mkdir(parents=True, exist_ok=True)
        part = parquet.with_suffix(".part")  # an interrupted download must not look complete
        urllib.request.urlretrieve(URL, part)
        part.replace(parquet)
    speakers: dict[int, list[dict]] = {}
    for row in pq.read_table(parquet).to_pylist():
        speakers.setdefault(row["speaker_id"], []).append(row)
    for speaker, rows in sorted(speakers.items()):
        rows.sort(key=lambda r: r["id"])
        for name, chosen in (("profile", rows[8:20]), ("source", rows[:5])):
            clips = []
            for row in chosen:
                clip, sr = sf.read(io.BytesIO(row["audio"]["bytes"]), dtype="float32")
                clips.append(clip)
            audio, spans = join(clips, sr)
            out = ROOT / f"spk{speaker}" / f"{name}.wav"
            out.parent.mkdir(parents=True, exist_ok=True)
            sf.write(out, audio, sr)
            meta = [
                {"start": round(a, 3), "end": round(b, 3), "text": r["text"]}
                for (a, b), r in zip(spans, chosen, strict=True)
            ]
            out.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
        source = ROOT / f"spk{speaker}" / "source.wav"
        video, part = source.with_suffix(".mp4"), source.with_suffix(".part.mp4")
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=0x20242c:s=1280x720:r=25"]
            + ["-i", str(source), "-shortest", "-c:v", "libx264", "-preset", "veryfast"]
            + ["-pix_fmt", "yuv420p", "-c:a", "aac", str(part)],
            check=True,
        )
        part.replace(video)
        print(speaker, "ready")


if __name__ == "__main__":
    main()
