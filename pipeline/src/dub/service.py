"""The boundary between the pipeline and its callers (CLI and API).

Every call works inside a job directory and can be repeated. Results that the next call
needs are stored there as JSON, so a caller only has to remember the directory.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from .types import (
    Accent,
    Analysis,
    DubbedSegment,
    Lang,
    LanguageResult,
    Progress,
    Translation,
    VoiceProfile,
)

OnProgress = Callable[[Progress], None]


def ignore_progress(_: Progress) -> None:
    pass


class PipelineService(Protocol):
    def build_profile(
        self, recordings: list[Path], profile_dir: Path, on_progress: OnProgress = ignore_progress
    ) -> VoiceProfile:
        """Create profile_dir/profile.json.

        Raises DubError: bad_audio, no_speech, too_short, too_long.
        """

    def verify_consent(self, recording: Path, statement: str, profile_dir: Path) -> float:
        """Check the spoken consent statement and return the text match from 0 to 1.

        Raises DubError: bad_audio, too_long, consent_mismatch, voice_mismatch, no_profile.
        """

    def analyze(
        self,
        media: Path,
        job_dir: Path,
        profile_dir: Path,
        on_progress: OnProgress = ignore_progress,
    ) -> Analysis:
        """Separate, transcribe, segment and map prosody.

        Raises DubError: bad_audio, no_speech, too_long, voice_mismatch, no_profile.
        """

    def dub(
        self,
        job_dir: Path,
        profile_dir: Path,
        lang: Lang,
        accent: Accent = Accent.NATIVE,
        on_progress: OnProgress = ignore_progress,
    ) -> LanguageResult:
        """Translate, synthesize, score and render one language.

        Raises DubError: translation_failed.
        """

    def resynthesize(
        self,
        job_dir: Path,
        profile_dir: Path,
        lang: Lang,
        segment_id: int,
        translation: Translation,
        accent: Accent = Accent.NATIVE,
        on_progress: OnProgress = ignore_progress,
    ) -> DubbedSegment:
        """Make new candidates for one segment. Call render afterwards to update the files.

        Raises DubError: not_found, empty_text.
        """

    def render(
        self, job_dir: Path, profile_dir: Path, lang: Lang, selections: dict[int, str]
    ) -> LanguageResult:
        """Rebuild the output files from the selected candidate ids by segment id."""
