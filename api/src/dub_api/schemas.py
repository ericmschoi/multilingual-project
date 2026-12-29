"""Request and response bodies. `api/openapi.json` is generated from these."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal

from dub.types import Accent, Lang, ProsodyMap, Translation, Word
from dub_eval.types import FitScore, SegmentMetrics
from pydantic import BaseModel, Field, model_validator


class ErrorBody(BaseModel):
    """Every error response has this shape."""

    code: str = Field(description="Stable identifier, for example voice_mismatch")
    message: str = Field(description="English text that can be shown to the user")


class Health(BaseModel):
    status: Literal["ok"]
    ffmpeg: bool = Field(description="False: ffmpeg is missing, so no recording can be read")


class Limits(BaseModel):
    """Upload rules, so the interface can check a file before sending it."""

    max_upload_bytes: int
    max_input_seconds: float
    min_profile_seconds: float = Field(description="Speech needed for a voice profile")
    extensions: list[str] = Field(description="Accepted file types, for example .wav")


class Consent(BaseModel):
    statement: str = Field(description="Korean sentence the user reads aloud")
    explanation: str = Field(description="What the statement means, in English")


# --- jobs --------------------------------------------------------------------------


class JobKind(StrEnum):
    CREATE_PROFILE = "create_profile"
    DUB = "dub"
    REGENERATE = "regenerate"
    RENDER = "render"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELED = "canceled"


class Job(BaseModel):
    """Background work. Poll until the status is succeeded, failed or canceled."""

    id: str
    kind: JobKind
    status: JobStatus
    stage: str = Field(
        description="Empty while queued. Otherwise for example profile, consent, separate, "
        "transcribe, translate, synthesize, score, mix"
    )
    progress: float = Field(ge=0, le=1, description="Share of the whole job that is done")
    message: str
    cancel_requested: bool = Field(description="True while a running job is about to stop")
    profile_id: str | None
    project_id: str | None
    lang: Lang | None = Field(description="For a dub job, the language being processed")
    segment_id: int | None
    error: ErrorBody | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


# --- voice profiles ----------------------------------------------------------------


class ProfileStatus(StrEnum):
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class Profile(BaseModel):
    id: str
    name: str
    status: ProfileStatus = Field(description="Only a ready profile can be used for dubbing")
    is_demo: bool = Field(description="Synthetic or public sample voice added by a local script")
    speech_seconds: float | None
    f0_median_hz: float | None
    consent_match: float | None = Field(
        description="How closely the consent recording matched the statement, 0 to 1"
    )
    audio_url: str | None = Field(description="Reference clip, once the profile is ready")
    error: ErrorBody | None
    job: Job | None = Field(description="The job that creates this profile")
    created_at: datetime


# --- projects ----------------------------------------------------------------------


class ProjectStatus(StrEnum):
    QUEUED = "queued"
    ANALYZING = "analyzing"
    DUBBING = "dubbing"
    READY = "ready"
    FAILED = "failed"
    CANCELED = "canceled"


class LanguageStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    READY = "ready"
    FAILED = "failed"
    CANCELED = "canceled"


class LanguageState(BaseModel):
    lang: Lang
    status: LanguageStatus = Field(
        description="A ready language can be played, edited and downloaded while others run"
    )
    progress: float = Field(ge=0, le=1)
    fit: FitScore | None
    needs_render: bool = Field(
        description="A selection or candidate changed after the output files were made"
    )
    error: ErrorBody | None


class Project(BaseModel):
    id: str
    name: str
    status: ProjectStatus = Field(
        description="ready: no dub job is active and at least one language is ready"
    )
    accent: Accent
    profile_id: str | None = Field(description="Null after the voice profile was deleted")
    duration: float | None = Field(description="Seconds; null until the analysis is done")
    has_video: bool
    source_audio_url: str | None = Field(description="Original audio as MP3, once available")
    languages: list[LanguageState]
    job: Job | None = Field(description="The latest analyze-and-dub job")
    error: ErrorBody | None
    created_at: datetime


class DubRequest(BaseModel):
    """Add languages, or run failed and canceled ones again."""

    languages: list[Lang] = Field(min_length=1)


# --- segments ----------------------------------------------------------------------


class CandidateDetail(BaseModel):
    id: str
    duration: float
    score: float = Field(description="Used for ranking; higher is better")
    metrics: SegmentMetrics
    voice_converted: bool
    audio_url: str


class SegmentDetail(BaseModel):
    """One source sentence in one language. Times are seconds in the source."""

    id: int
    start: float
    end: float
    source_text: str
    words: list[Word] = Field(description="Source words; emphasized marks the stressed ones")
    prosody: ProsodyMap
    source_audio_url: str
    translation: Translation | None = Field(
        description="Null until this language is dubbed. length_ratio is the estimated speech "
        "time divided by the time available; above 1 the sentence has to be sped up or cut"
    )
    stale: bool = Field(description="The translation was edited after the audio was made")
    candidates: list[CandidateDetail] = Field(description="Best score first")
    selected: str | None = Field(description="Candidate id used in the next render")


class SegmentEdit(BaseModel):
    """Send at least one field."""

    text: str | None = Field(None, min_length=1, max_length=1000)
    emphasis: list[str] | None = Field(
        None,
        max_length=50,
        description="Words copied exactly from the text. When only text is sent, "
        "words that no longer occur are dropped",
    )

    @model_validator(mode="after")
    def _check(self):
        if self.text is None and self.emphasis is None:
            raise ValueError("Send text or emphasis.")
        if self.text is not None and not self.text.strip():
            raise ValueError("Enter a translation.")
        return self


class CandidateChoice(BaseModel):
    candidate_id: str


# --- results -----------------------------------------------------------------------


class FileKind(StrEnum):
    WAV = "wav"
    MP3 = "mp3"
    SRT = "srt"
    MP4 = "mp4"


class Download(BaseModel):
    kind: FileKind
    file_name: str
    size: int = Field(description="Bytes")
    url: str


class SegmentReport(BaseModel):
    segment_id: int
    start: float
    end: float
    source_text: str
    translation: str
    score: float | None
    metrics: SegmentMetrics
    stale: bool


class LanguageReport(BaseModel):
    lang: Lang
    metrics: SegmentMetrics
    fit: FitScore | None
    segments: list[SegmentReport] = Field(description="Scores of the selected candidates")
    audio_url: str = Field(description="Finished dub as WAV; changes after each render")
    downloads: list[Download] = Field(description="mp4 is present only for video sources")
    needs_render: bool
    rendered_at: datetime
