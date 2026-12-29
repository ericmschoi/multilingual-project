"""Write recordings that work with pipeline/config/fake.yaml to data/fake.

consent.wav, voice.wav and input.* share one voice. other_voice.wav is refused.
"""

import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf
from dub.testing import tone

RATE = 48000


def speech(hz: float = 140.0, sentences: int = 3, seconds: float = 2.4, gap: float = 0.8):
    """Tones with pauses. The fake recognizer hears one sentence per tone."""
    quiet = np.random.default_rng(0).normal(0, 2e-4, int(gap * RATE)).astype(np.float32)
    parts = [quiet]
    for i in range(sentences):
        parts += [tone(seconds, RATE, hz, seed=i), quiet]
    return np.concatenate(parts)


def main(folder: Path = Path("data/fake")) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    sf.write(folder / "consent.wav", speech(sentences=1), RATE)
    sf.write(folder / "voice.wav", speech(sentences=6), RATE)
    sf.write(folder / "input.wav", speech(), RATE)
    sf.write(folder / "other_voice.wav", speech(hz=300), RATE)
    command = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=320x180:r=10"]
    command += ["-i", folder / "input.wav", "-shortest", "-pix_fmt", "yuv420p"]
    subprocess.run([*command, folder / "input.mp4"], check=True)
    print(f"Wrote test recordings to {folder}")


if __name__ == "__main__":
    main()
