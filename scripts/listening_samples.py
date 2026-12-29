"""Collect clips for a listening comparison in data/listening (not committed).

Needs the benchmark clips in data/benchmark (dub_eval.benchmark) and, for full dubs, finished
projects in the app.
"""

import json
import shutil
from pathlib import Path

import soundfile as sf
from dub.engines.vc import OpenVoiceVC

BENCH, OUT = Path("data/benchmark"), Path("data/listening")
LANGS = ("en", "ja", "zh", "fr")


def main() -> None:
    cases = json.loads(Path("eval/cases/tts.json").read_text())
    vc = OpenVoiceVC()
    first = {c["speaker"]: c for c in reversed(cases)}
    for speaker, case in first.items():
        name = f"{speaker}_{case['segment']}"
        folder = OUT / f"sentence-{speaker}"
        folder.mkdir(parents=True, exist_ok=True)
        reference = BENCH / "refs" / f"{name}.wav"
        shutil.copy(reference, folder / "0-original.wav")
        for lang in LANGS:
            clip = BENCH / "VoxCPM2" / f"{name}_{lang}.wav"
            shutil.copy(clip, folder / f"{lang}-voxcpm2.wav")
            shutil.copy(BENCH / "Qwen3TTS" / clip.name, folder / f"{lang}-qwen3.wav")
            shutil.copy(
                BENCH / "VoxCPM2+keep_korean" / clip.name, folder / f"{lang}-korean-accent.wav"
            )
            audio, sr = sf.read(clip, dtype="float32")
            moved, rate = vc.convert(audio, sr, Path(f"data/demo/voice-{speaker}/reference.wav"))
            sf.write(folder / f"{lang}-voxcpm2-timbre-correction.wav", moved, rate)
    print(f"Wrote {sum(1 for _ in OUT.rglob('*.wav'))} files to {OUT}")


if __name__ == "__main__":
    main()
