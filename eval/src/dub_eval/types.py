"""Metric result types shared by the pipeline, the benchmark runner and the API."""

from __future__ import annotations

from pydantic import BaseModel


class SegmentMetrics(BaseModel):
    """Quality of one dubbed segment. None means the metric could not be measured."""

    speaker_similarity: float | None = None
    ltas_distance_db: float | None = None
    f0_correlation: float | None = None
    loudness_correlation: float | None = None
    pause_match: float | None = None
    pitch_range_ratio: float | None = None
    loudness_diff_lu: float | None = None
    mos: float | None = None
    error_rate: float | None = None
    duration_ratio: float | None = None


class FitScore(BaseModel):
    """How well one language suits the speaker, from 0 to 100."""

    lang: str
    score: float
    similarity: float
    naturalness: float
    range_match: float
    explanation: str
