"""HTTP routes. Paths and types here are the contract with the web interface."""

from __future__ import annotations

from typing import Annotated

from dub.types import Accent, Lang
from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import FileResponse

from . import schemas as s

router = APIRouter(prefix="/api")

Name = Annotated[str, Form(max_length=200, description="Shown in lists")]
AUDIO = {200: {"description": "Audio; supports Range requests", "content": {"audio/*": {}}}}
FILE = {200: {"description": "File", "content": {"application/octet-stream": {}}}}


@router.get("/health", tags=["system"])
def health() -> s.Health:
    raise NotImplementedError


@router.get("/limits", tags=["system"])
def get_limits() -> s.Limits:
    raise NotImplementedError


# --- voice profiles ----------------------------------------------------------------


@router.get("/consent", tags=["profiles"])
def get_consent() -> s.Consent:
    """The statement to read aloud before a voice profile is made."""
    raise NotImplementedError


@router.get("/profiles", tags=["profiles"])
def list_profiles() -> list[s.Profile]:
    raise NotImplementedError


@router.post("/profiles", status_code=202, tags=["profiles"])
def create_profile(
    consent: Annotated[UploadFile, File(description="The user reading the consent statement")],
    recordings: Annotated[list[UploadFile], File(description="One or more voice recordings")],
    name: Name = "My voice",
) -> s.Profile:
    """Build a profile and check the consent recording. Browser recordings are accepted.

    When a check fails, the profile becomes `failed` and its recordings are deleted.
    """
    raise NotImplementedError


@router.get("/profiles/{profile_id}", tags=["profiles"])
def get_profile(profile_id: str) -> s.Profile:
    raise NotImplementedError


@router.delete("/profiles/{profile_id}", status_code=204, tags=["profiles"])
def delete_profile(profile_id: str) -> None:
    """Delete the profile and its files. Existing projects keep their results."""
    raise NotImplementedError


@router.get(
    "/profiles/{profile_id}/audio",
    tags=["profiles"],
    response_class=FileResponse,
    responses=AUDIO,
)
def get_profile_audio(profile_id: str) -> FileResponse:
    raise NotImplementedError


# --- projects ----------------------------------------------------------------------


@router.get("/projects", tags=["projects"])
def list_projects() -> list[s.Project]:
    """Newest first."""
    raise NotImplementedError


@router.post("/projects", status_code=202, tags=["projects"])
def create_project(
    media: Annotated[UploadFile, File(description="Korean audio or video")],
    languages: Annotated[list[Lang], Form(min_length=1, description="Repeat the field")],
    profile_id: Annotated[str, Form()],
    accent: Annotated[Accent, Form()] = Accent.NATIVE,
    name: Annotated[str | None, Form(max_length=200, description="Default: the file name")] = None,
) -> s.Project:
    """Upload a recording and start dubbing it."""
    raise NotImplementedError


@router.get("/projects/{project_id}", tags=["projects"])
def get_project(project_id: str) -> s.Project:
    raise NotImplementedError


@router.delete("/projects/{project_id}", status_code=204, tags=["projects"])
def delete_project(project_id: str) -> None:
    """Delete the project and all of its files."""
    raise NotImplementedError


@router.post("/projects/{project_id}/dub", status_code=202, tags=["projects"])
def dub_languages(project_id: str, body: s.DubRequest) -> s.Job:
    """Add languages, or retry failed and canceled ones."""
    raise NotImplementedError


@router.get(
    "/projects/{project_id}/source",
    tags=["projects"],
    response_class=FileResponse,
    responses=AUDIO,
)
def get_source_audio(project_id: str) -> FileResponse:
    raise NotImplementedError


@router.get(
    "/projects/{project_id}/segments/{segment_id}/source",
    tags=["segments"],
    response_class=FileResponse,
    responses=AUDIO,
)
def get_segment_source_audio(project_id: str, segment_id: int) -> FileResponse:
    raise NotImplementedError


# --- one language ------------------------------------------------------------------

LANG = "/projects/{project_id}/languages/{lang}"
SEGMENT = LANG + "/segments/{segment_id}"


@router.get(LANG + "/segments", tags=["segments"])
def list_segments(project_id: str, lang: Lang) -> list[s.SegmentDetail]:
    """Empty until the analysis is done; without translations until the language is dubbed."""
    raise NotImplementedError


@router.patch(SEGMENT, tags=["segments"])
def edit_segment(
    project_id: str, lang: Lang, segment_id: int, body: s.SegmentEdit
) -> s.SegmentDetail:
    """Change the translation. The audio stays as it is until the segment is regenerated."""
    raise NotImplementedError


@router.post(SEGMENT + "/regenerate", status_code=202, tags=["segments"])
def regenerate_segment(project_id: str, lang: Lang, segment_id: int) -> s.Job:
    """Make new candidates from the current translation and select the best one."""
    raise NotImplementedError


@router.post(SEGMENT + "/select", tags=["segments"])
def select_candidate(
    project_id: str, lang: Lang, segment_id: int, body: s.CandidateChoice
) -> s.SegmentDetail:
    """Choose the candidate for the next render."""
    raise NotImplementedError


@router.get(
    SEGMENT + "/candidates/{candidate_id}/audio",
    tags=["segments"],
    response_class=FileResponse,
    responses=AUDIO,
)
def get_candidate_audio(
    project_id: str, lang: Lang, segment_id: int, candidate_id: str
) -> FileResponse:
    raise NotImplementedError


@router.post(LANG + "/render", status_code=202, tags=["results"])
def render_language(project_id: str, lang: Lang) -> s.Job:
    """Rebuild the output files from the selected candidates."""
    raise NotImplementedError


@router.get(LANG + "/result", tags=["results"])
def get_result(project_id: str, lang: Lang) -> s.LanguageReport:
    raise NotImplementedError


@router.get(LANG + "/audio", tags=["results"], response_class=FileResponse, responses=AUDIO)
def get_dub_audio(project_id: str, lang: Lang) -> FileResponse:
    """The finished dub, for playback."""
    raise NotImplementedError


@router.get(LANG + "/files/{kind}", tags=["results"], response_class=FileResponse, responses=FILE)
def download_file(project_id: str, lang: Lang, kind: s.FileKind) -> FileResponse:
    """Download an output with a readable file name."""
    raise NotImplementedError


# --- jobs --------------------------------------------------------------------------


@router.get("/jobs", tags=["jobs"])
def list_jobs(
    project_id: str | None = None, profile_id: str | None = None, active: bool = False
) -> list[s.Job]:
    """Newest first. `active=true` returns only queued and running jobs."""
    raise NotImplementedError


@router.get("/jobs/{job_id}", tags=["jobs"])
def get_job(job_id: str) -> s.Job:
    raise NotImplementedError


@router.post("/jobs/{job_id}/cancel", tags=["jobs"])
def cancel_job(job_id: str) -> s.Job:
    """A queued job stops at once, a running one at its next step."""
    raise NotImplementedError
