"""Interfaces for replaceable models. Implementations are named in the YAML config."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable

import numpy as np

from ..types import Accent, Lang, Segment, Translation, Word


@runtime_checkable
class Engine(Protocol):
    def unload(self) -> None:
        """Free model memory. The next call loads the model again."""


@runtime_checkable
class ASREngine(Engine, Protocol):
    def transcribe(self, audio: np.ndarray, sr: int, lang: str) -> list[Word]:
        """Words with timestamps in seconds."""


@runtime_checkable
class SeparationEngine(Engine, Protocol):
    def separate(self, audio: np.ndarray, sr: int) -> tuple[np.ndarray, np.ndarray]:
        """Split (channels, samples) into mono vocals and a background of the input shape."""


@runtime_checkable
class VADEngine(Engine, Protocol):
    def spans(self, audio: np.ndarray, sr: int) -> list[tuple[float, float]]:
        """Speech regions in seconds."""


@runtime_checkable
class TranslationEngine(Engine, Protocol):
    def translate(
        self, segments: list[Segment], lang: Lang, budgets: dict[int, float]
    ) -> dict[int, Translation]:
        """Translate by segment id. A budget is the seconds available when spoken."""

    def shorten(self, segment: Segment, current: Translation, lang: Lang) -> Translation:
        """Return a shorter translation with the same meaning."""


@runtime_checkable
class TTSEngine(Engine, Protocol):
    sample_rate: int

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
        """Speak text with the voice and delivery of the reference clip."""


@runtime_checkable
class VCEngine(Engine, Protocol):
    def convert(self, audio: np.ndarray, sr: int, target: Path) -> tuple[np.ndarray, int]:
        """Move the timbre toward the target clip and keep the pronunciation."""


@runtime_checkable
class LipSyncEngine(Engine, Protocol):
    """Phase 2."""

    def sync(self, video: Path, audio: Path, output: Path) -> None: ...


@runtime_checkable
class JudgeEngine(Engine, Protocol):
    """Model-based measurements used to score candidates."""

    def embed(self, audio: np.ndarray, sr: int) -> np.ndarray:
        """Unit-length speaker embedding."""

    def mos(self, audio: np.ndarray, sr: int) -> float:
        """Predicted naturalness from 1 to 5."""
