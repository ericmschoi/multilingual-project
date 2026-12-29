"""Data exchanged between pipeline stages, the CLI and the API."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from dub_eval.types import FitScore, SegmentMetrics
from pydantic import BaseModel, Field


class Lang(StrEnum):
    EN = "en"
    JA = "ja"
    ZH = "zh"
    FR = "fr"


class Accent(StrEnum):
    NATIVE = "native"
    KEEP_KOREAN = "keep_korean"


class Word(BaseModel):
    text: str
    start: float
    end: float
    emphasized: bool = False


class NonVerbal(BaseModel):
    """A breath, laugh or filler that is kept at its original position."""

    kind: Literal["breath", "laugh", "filler"]
    start: float
    end: float


class ProsodyMap(BaseModel):
    f0_median_hz: float | None = None
    f0_semitones: list[float] = Field(
        default_factory=list, description="Contour relative to the profile median"
    )
    loudness_db: list[float] = Field(default_factory=list)
    lufs: float | None = None
    pause_before: float = 0.0
    pause_after: float = 0.0
    syllables_per_second: float = 0.0
    energy: Literal["calm", "neutral", "excited"] = "neutral"


class Segment(BaseModel):
    """One source sentence. Times are seconds in the source recording."""

    id: int
    start: float
    end: float
    text: str
    words: list[Word] = Field(default_factory=list)
    prosody: ProsodyMap = Field(default_factory=ProsodyMap)
    reference_ok: bool = Field(True, description="False: use the profile clip as the reference")

    @property
    def duration(self) -> float:
        return self.end - self.start


class Analysis(BaseModel):
    """Output of input preparation and prosody mapping."""

    duration: float
    segments: list[Segment]
    nonverbal: list[NonVerbal] = Field(default_factory=list)


class Translation(BaseModel):
    text: str
    register_: Literal["casual", "formal"] = Field("formal", alias="register")
    emphasis: list[str] = Field(default_factory=list, description="Words of text to stress")
    length_ratio: float = Field(1.0, description="Estimated speech time / source time")

    model_config = {"populate_by_name": True}


class Candidate(BaseModel):
    id: str
    file: str = Field(description="Path relative to the job directory")
    seed: int
    duration: float
    score: float
    metrics: SegmentMetrics
    voice_converted: bool = False


class DubbedSegment(BaseModel):
    segment_id: int
    translation: Translation
    candidates: list[Candidate] = Field(default_factory=list)
    selected: str | None = None

    @property
    def chosen(self) -> Candidate | None:
        return next((c for c in self.candidates if c.id == self.selected), None)


class LanguageResult(BaseModel):
    lang: Lang
    segments: list[DubbedSegment]
    metrics: SegmentMetrics = Field(default_factory=SegmentMetrics)
    fit: FitScore | None = None
    files: dict[str, str] = Field(
        default_factory=dict, description="wav, mp3, srt, mp4 -> path relative to the job directory"
    )


class VoiceProfile(BaseModel):
    embedding: list[float]
    f0_median_hz: float
    f0_p5_hz: float
    f0_p95_hz: float
    lufs: float
    syllables_per_second: float
    ltas_db: list[float]
    reference_file: str
    reference_text: str
    breath_files: list[str] = Field(default_factory=list)
    speech_seconds: float


class Progress(BaseModel):
    stage: str
    fraction: float = Field(ge=0, le=1)
    message: str = ""


class DubError(Exception):
    """An input or processing problem that can be shown to the user."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message
