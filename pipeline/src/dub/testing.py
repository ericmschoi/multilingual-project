"""Small deterministic engines. They run the real pipeline in tests without model weights."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from dub_eval import signal as sig

from .types import Accent, Lang, Segment, Translation, Word


def tone(seconds: float, sr: int, hz: float = 140.0, gain: float = 0.12, seed: int = 0):
    """A voice-like harmonic tone with moving pitch and syllable-rate level changes."""
    t = np.arange(int(seconds * sr)) / sr
    f0 = hz * 2 ** (0.18 * np.sin(2 * np.pi * (0.5 + 0.05 * seed) * t + seed))
    phase = 2 * np.pi * np.cumsum(f0) / sr
    wave = sum(np.sin(k * phase) / k for k in range(1, 20))
    return (gain * wave * (0.75 + 0.25 * np.sin(2 * np.pi * 4 * t))).astype(np.float32)


class _Fake:
    def unload(self) -> None:
        pass


class FakeVAD(_Fake):
    def spans(self, audio: np.ndarray, sr: int) -> list[tuple[float, float]]:
        level = sig.rms_db(audio, sr)
        on = np.append(level > max(level.max() - 25, -50), False)
        out, start = [], None
        for i, loud in enumerate(on):
            if loud and start is None:
                start = i
            elif not loud and start is not None:
                if (i - start) * sig.FRAME_S > 0.25:
                    out.append((start * sig.FRAME_S, i * sig.FRAME_S))
                start = None
        return out


class FakeASR(_Fake):
    """Returns one sentence per speech region."""

    def __init__(self, sentence: str = "오늘은 정말 좋은 날입니다."):
        self.sentence = sentence

    def transcribe(self, audio: np.ndarray, sr: int, lang: str) -> list[Word]:
        words = []
        for a, b in FakeVAD().spans(audio, sr):
            parts = self.sentence.split()
            step = (b - a) / len(parts)
            words += [
                Word(text=" " + w, start=a + i * step, end=a + (i + 1) * step)
                for i, w in enumerate(parts)
            ]
        return words


class FakeSeparation(_Fake):
    def separate(self, audio: np.ndarray, sr: int) -> tuple[np.ndarray, np.ndarray]:
        return audio.mean(axis=0), np.zeros_like(audio)


class FakeTranslation(_Fake):
    text = {
        Lang.EN: "Today is a really good day.",
        Lang.JA: "今日は本当にいい日です。",
        Lang.ZH: "今天真是个好日子。",
        Lang.FR: "C'est vraiment une belle journée.",
    }

    def translate(
        self, segments: list[Segment], lang: Lang, budgets: dict[int, float]
    ) -> dict[int, Translation]:
        return {s.id: Translation(text=self.text[lang]) for s in segments}

    def shorten(self, segment: Segment, current: Translation, lang: Lang) -> Translation:
        return current.model_copy(update={"text": current.text[: len(current.text) // 2]})


class FakeTTS(_Fake):
    """Speaks a tone whose length follows the text, at the pitch of the reference."""

    sample_rate = 24000

    def __init__(self, seconds_per_character: float = 0.06):
        self.pace = seconds_per_character

    def synthesize(
        self,
        text: str,
        lang: Lang,
        reference: Path,
        reference_text: str,
        *,
        seed: int,
        accent: Accent = Accent.NATIVE,
    ) -> np.ndarray:
        import soundfile as sf

        clip, sr = sf.read(reference, dtype="float32")
        f0 = sig.f0_track(clip, sr)
        hz = float(np.median(f0[f0 > 0])) if (f0 > 0).any() else 140.0
        silence = np.zeros(self.sample_rate // 5, np.float32)
        spoken = tone(max(0.3, len(text) * self.pace), self.sample_rate, hz, seed=seed)
        return np.concatenate([silence, spoken, silence])


class FakeJudge(_Fake):
    """Embeds the median pitch, so tones at different pitches are different speakers."""

    def embed(self, audio: np.ndarray, sr: int) -> np.ndarray:
        f0 = sig.f0_track(audio, sr)
        hz = float(np.median(f0[f0 > 0])) if (f0 > 0).any() else 60.0
        angle = np.log2(hz / 60) * np.pi / 2
        return np.array([np.cos(angle), np.sin(angle)])

    def mos(self, audio: np.ndarray, sr: int) -> float:
        return 4.0
