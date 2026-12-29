"""HTTP routes. Paths and types here are the contract with the web interface."""

from __future__ import annotations

import mimetypes
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from dub.pipeline import Pipeline
from dub.types import Accent, Lang, Translation
from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from . import db as m
from . import schemas as s
from . import views
from .errors import ApiError, not_found
from .settings import CONSENT_EXPLANATION, Settings
from .storage import EXTENSIONS, Storage, display_name, inside, remove, save, title_from
from .worker import CANCELED, Worker


@dataclass
class Context:
    """What requests share. Created when the server starts."""

    settings: Settings
    sessions: m.SessionFactory
    storage: Storage
    pipeline: Pipeline
    worker: Worker


def _context(request: Request) -> Context:
    return request.app.state.context


Ctx = Annotated[Context, Depends(_context)]

router = APIRouter(prefix="/api")

Name = Annotated[str, Form(max_length=200, description="Shown in lists")]
AUDIO = {200: {"description": "Audio; supports Range requests", "content": {"audio/*": {}}}}
NO_CACHE = {"Cache-Control": "no-cache"}
ACTIVE = ("queued", "running")
FILE = {200: {"description": "File", "content": {"application/octet-stream": {}}}}


@router.get("/health", tags=["system"])
def health() -> s.Health:
    return s.Health(status="ok", ffmpeg=bool(shutil.which("ffmpeg") and shutil.which("ffprobe")))


@router.get("/limits", tags=["system"])
def get_limits(ctx: Ctx) -> s.Limits:
    pipeline = ctx.pipeline.settings
    return s.Limits(
        max_upload_bytes=ctx.settings.max_upload_bytes,
        max_input_seconds=pipeline.max_input_seconds,
        min_profile_seconds=pipeline.min_profile_seconds,
        extensions=EXTENSIONS,
    )


# --- voice profiles ----------------------------------------------------------------


@router.get("/consent", tags=["profiles"])
def get_consent(ctx: Ctx) -> s.Consent:
    """The statement to read aloud before a voice profile is made."""
    return s.Consent(statement=ctx.settings.consent_statement, explanation=CONSENT_EXPLANATION)


@router.get("/profiles", tags=["profiles"])
def list_profiles(ctx: Ctx) -> list[s.Profile]:
    with ctx.sessions() as db:
        rows = db.scalars(select(m.VoiceProfile).order_by(m.VoiceProfile.created_at.desc()))
        return [views.profile(db, row) for row in rows]


@router.post("/profiles", status_code=202, tags=["profiles"])
def create_profile(
    consent: Annotated[UploadFile, File(description="The user reading the consent statement")],
    recordings: Annotated[list[UploadFile], File(description="One or more voice recordings")],
    ctx: Ctx,
    name: Name = "My voice",
) -> s.Profile:
    """Build a profile and check the consent recording. Browser recordings are accepted.

    When a check fails, the profile becomes `failed` and its recordings are deleted.
    """
    row = m.VoiceProfile(
        id=m.new_id(), name=display_name(name, "My voice"), status="processing", is_demo=False
    )
    job = m.Job(kind="create_profile", profile_id=row.id)
    folder = ctx.storage.profile(row.id)
    longest = ctx.pipeline.settings.max_input_seconds
    try:
        save(consent, folder / "uploads", "consent", longest)
        for i, recording in enumerate(recordings):
            save(recording, folder / "uploads", f"recording_{i:03}", longest)
        with ctx.sessions.begin() as db:
            db.add(row)
            db.flush()
            db.add(job)
    except BaseException:
        remove(folder)
        raise
    ctx.worker.notify()
    return get_profile(row.id, ctx)


@router.get("/profiles/{profile_id}", tags=["profiles"])
def get_profile(profile_id: str, ctx: Ctx) -> s.Profile:
    with ctx.sessions() as db:
        return views.profile(db, _get(db, m.VoiceProfile, profile_id, "voice profile"))


@router.delete("/profiles/{profile_id}", status_code=204, tags=["profiles"])
def delete_profile(profile_id: str, ctx: Ctx) -> None:
    """Delete the profile and its files. Existing projects keep their results."""
    with ctx.worker.lock, ctx.sessions.begin() as db:
        row = _get(db, m.VoiceProfile, profile_id, "voice profile")
        projects = select(m.Project.id).filter_by(profile_id=profile_id)
        _stop_jobs(db, ctx, or_(m.Job.profile_id == profile_id, m.Job.project_id.in_(projects)))
        db.delete(row)
        db.flush()
        remove(ctx.storage.profile(profile_id))


@router.get(
    "/profiles/{profile_id}/audio",
    tags=["profiles"],
    response_class=FileResponse,
    responses=AUDIO,
)
def get_profile_audio(profile_id: str, ctx: Ctx) -> FileResponse:
    with ctx.sessions() as db:
        row = _get(db, m.VoiceProfile, profile_id, "voice profile")
    if row.status != "ready":
        raise _not_ready("voice profile")
    return _audio(inside(ctx.storage.voice(profile_id), "reference.wav", "recording"))


# --- projects ----------------------------------------------------------------------


@router.get("/projects", tags=["projects"])
def list_projects(ctx: Ctx) -> list[s.Project]:
    """Newest first."""
    with ctx.sessions() as db:
        rows = db.scalars(select(m.Project).order_by(m.Project.created_at.desc()))
        return [views.project(db, row) for row in rows]


@router.post("/projects", status_code=202, tags=["projects"])
def create_project(
    media: Annotated[UploadFile, File(description="Korean audio or video")],
    languages: Annotated[list[Lang], Form(min_length=1, description="Repeat the field")],
    profile_id: Annotated[str, Form()],
    ctx: Ctx,
    accent: Annotated[Accent, Form()] = Accent.NATIVE,
    name: Annotated[str | None, Form(max_length=200, description="Default: the file name")] = None,
) -> s.Project:
    """Upload a recording and start dubbing it."""
    with ctx.sessions() as db:
        _usable_profile(db, profile_id)
    title = title_from(media.filename)
    row = m.Project(
        id=m.new_id(), profile_id=profile_id, name=display_name(name, title), accent=accent.value
    )
    langs = [x.value for x in dict.fromkeys(languages)]
    folder = ctx.storage.project(row.id)
    try:
        row.media_file = save(media, folder, "source", ctx.pipeline.settings.max_input_seconds).name
        with ctx.worker.lock, ctx.sessions.begin() as db:
            _usable_profile(db, profile_id)  # it may have been deleted during the upload
            db.add(row)
            db.flush()
            for i, lang in enumerate(langs):
                db.add(m.ProjectLanguage(project_id=row.id, lang=lang, position=i))
            db.add(m.Job(kind="dub", project_id=row.id, languages=langs))
    except BaseException:
        remove(folder)
        raise
    ctx.worker.notify()
    return get_project(row.id, ctx)


@router.get("/projects/{project_id}", tags=["projects"])
def get_project(project_id: str, ctx: Ctx) -> s.Project:
    with ctx.sessions() as db:
        return views.project(db, _get(db, m.Project, project_id, "project"))


@router.delete("/projects/{project_id}", status_code=204, tags=["projects"])
def delete_project(project_id: str, ctx: Ctx) -> None:
    """Delete the project and all of its files."""
    with ctx.worker.lock, ctx.sessions.begin() as db:
        row = _get(db, m.Project, project_id, "project")
        _stop_jobs(db, ctx, m.Job.project_id == project_id)
        db.delete(row)
        db.flush()
        remove(ctx.storage.project(project_id))


@router.post("/projects/{project_id}/dub", status_code=202, tags=["projects"])
def dub_languages(project_id: str, body: s.DubRequest, ctx: Ctx) -> s.Job:
    """Add languages, or retry failed and canceled ones."""
    wanted = [x.value for x in dict.fromkeys(body.languages)]
    with ctx.worker.lock, ctx.sessions.begin() as db:
        project = _get(db, m.Project, project_id, "project")
        _usable_profile(db, project.profile_id)
        if _active_job(db, kind="dub", project_id=project_id):
            raise ApiError(409, "busy", "This project is already being dubbed.")
        rows = {x.lang: x for x in views.languages(db, project_id)}
        if any(x in rows and rows[x].status == "ready" for x in wanted):
            raise ApiError(409, "already_dubbed", "This language is already dubbed.")
        for lang in wanted:
            if lang not in rows:
                rows[lang] = m.ProjectLanguage(project_id=project_id, lang=lang, position=len(rows))
                db.add(rows[lang])
            rows[lang].status, rows[lang].progress, rows[lang].error = "pending", 0.0, None
        job = _add_job(db, kind="dub", project_id=project_id, languages=wanted)
    ctx.worker.notify()
    return views.job(job)


@router.get(
    "/projects/{project_id}/source",
    tags=["projects"],
    response_class=FileResponse,
    responses=AUDIO,
)
def get_source_audio(project_id: str, ctx: Ctx) -> FileResponse:
    with ctx.sessions() as db:
        project = _get(db, m.Project, project_id, "project")
    if not project.has_source_audio:
        raise _not_ready("recording")
    return _audio(ctx.storage.source_audio(project_id))


@router.get(
    "/projects/{project_id}/segments/{segment_id}/source",
    tags=["segments"],
    response_class=FileResponse,
    responses=AUDIO,
)
def get_segment_source_audio(project_id: str, segment_id: int, ctx: Ctx) -> FileResponse:
    with ctx.sessions() as db:
        project = _get(db, m.Project, project_id, "project")
    if not project.analyzed:
        raise _not_ready("recording")
    _check_segment_id(segment_id)
    return _audio(inside(ctx.storage.job(project_id), f"refs/{segment_id}.wav", "segment"))


# --- one language ------------------------------------------------------------------

LANG = "/projects/{project_id}/languages/{lang}"
SEGMENT = LANG + "/segments/{segment_id}"


@router.get(LANG + "/segments", tags=["segments"])
def list_segments(project_id: str, lang: Lang, ctx: Ctx) -> list[s.SegmentDetail]:
    """Empty until the analysis is done; without translations until the language is dubbed."""
    with ctx.sessions() as db:
        _language(db, project_id, lang)
        return [views.segment(row) for row in views.segments(db, project_id, lang)]


@router.patch(SEGMENT, tags=["segments"])
def edit_segment(
    project_id: str, lang: Lang, segment_id: int, body: s.SegmentEdit, ctx: Ctx
) -> s.SegmentDetail:
    """Change the translation. The audio stays as it is until the segment is regenerated."""
    with ctx.sessions.begin() as db:
        row = _segment(db, project_id, lang, segment_id)
        current = Translation.model_validate(row.translation)
        # One line: subtitles use blank lines as separators.
        text = " ".join(body.text.split()) if body.text is not None else current.text
        if body.emphasis is None:
            emphasis = [w for w in current.emphasis if w in text]
        else:
            emphasis = [w.strip() for w in body.emphasis if w.strip()]
            missing = next((w for w in emphasis if w not in text), None)
            if missing:
                raise ApiError(422, "bad_emphasis", f"“{missing}” is not in the translation.")
        edited = current.model_copy(update={"text": text, "emphasis": emphasis})
        row.translation = views.dump_translation(edited, lang, row.budget)
        return views.segment(row)


@router.post(SEGMENT + "/regenerate", status_code=202, tags=["segments"])
def regenerate_segment(project_id: str, lang: Lang, segment_id: int, ctx: Ctx) -> s.Job:
    """Make new candidates from the current translation and select the best one."""
    with ctx.worker.lock, ctx.sessions.begin() as db:
        _segment(db, project_id, lang, segment_id)
        _usable_profile(db, _get(db, m.Project, project_id, "project").profile_id)
        job = _join_or_add(
            db, kind="regenerate", project_id=project_id, lang=lang.value, segment_id=segment_id
        )
    ctx.worker.notify()
    return views.job(job)


@router.post(SEGMENT + "/select", tags=["segments"])
def select_candidate(
    project_id: str, lang: Lang, segment_id: int, body: s.CandidateChoice, ctx: Ctx
) -> s.SegmentDetail:
    """Choose the candidate for the next render."""
    with ctx.sessions.begin() as db:
        row = _segment(db, project_id, lang, segment_id)
        if body.candidate_id not in {c["id"] for c in row.candidates}:
            raise not_found("candidate")
        if row.selected != body.candidate_id:
            row.selected = body.candidate_id
            _language(db, project_id, lang).needs_render = True
        return views.segment(row)


@router.get(
    SEGMENT + "/candidates/{candidate_id}/audio",
    tags=["segments"],
    response_class=FileResponse,
    responses=AUDIO,
)
def get_candidate_audio(
    project_id: str, lang: Lang, segment_id: int, candidate_id: str, ctx: Ctx
) -> FileResponse:
    with ctx.sessions() as db:
        row = _segment(db, project_id, lang, segment_id)
    name = next((c["file"] for c in row.candidates if c["id"] == candidate_id), None)
    if name is None:
        raise not_found("candidate")
    return _audio(inside(ctx.storage.job(project_id), name, "candidate"))


@router.post(LANG + "/render", status_code=202, tags=["results"])
def render_language(project_id: str, lang: Lang, ctx: Ctx) -> s.Job:
    """Rebuild the output files from the selected candidates."""
    with ctx.worker.lock, ctx.sessions.begin() as db:
        _ready_language(db, project_id, lang)
        job = _join_or_add(db, kind="render", project_id=project_id, lang=lang.value)
    ctx.worker.notify()
    return views.job(job)


@router.get(LANG + "/result", tags=["results"])
def get_result(project_id: str, lang: Lang, ctx: Ctx) -> s.LanguageReport:
    with ctx.sessions() as db:
        row = _ready_language(db, project_id, lang)
        project = _get(db, m.Project, project_id, "project")
        return views.report(db, ctx.storage, project, row)


@router.get(LANG + "/audio", tags=["results"], response_class=FileResponse, responses=AUDIO)
def get_dub_audio(project_id: str, lang: Lang, ctx: Ctx) -> FileResponse:
    """The finished dub, for playback."""
    return _audio(_output(ctx, project_id, lang, "wav")[0])


@router.get(LANG + "/files/{kind}", tags=["results"], response_class=FileResponse, responses=FILE)
def download_file(project_id: str, lang: Lang, kind: s.FileKind, ctx: Ctx) -> FileResponse:
    """Download an output with a readable file name."""
    path, name = _output(ctx, project_id, lang, kind)
    return FileResponse(path, filename=name, headers=NO_CACHE)


# --- jobs --------------------------------------------------------------------------


@router.get("/jobs", tags=["jobs"])
def list_jobs(
    ctx: Ctx, project_id: str | None = None, profile_id: str | None = None, active: bool = False
) -> list[s.Job]:
    """Newest first. `active=true` returns only queued and running jobs."""
    query = select(m.Job).order_by(m.Job.created_at.desc()).limit(200)
    if project_id:
        query = query.filter_by(project_id=project_id)
    if profile_id:
        query = query.filter_by(profile_id=profile_id)
    if active:
        query = query.where(m.Job.status.in_(ACTIVE))
    with ctx.sessions() as db:
        return [views.job(row) for row in db.scalars(query)]


@router.get("/jobs/{job_id}", tags=["jobs"])
def get_job(job_id: str, ctx: Ctx) -> s.Job:
    with ctx.sessions() as db:
        return views.job(_get(db, m.Job, job_id, "job"))


@router.post("/jobs/{job_id}/cancel", tags=["jobs"])
def cancel_job(job_id: str, ctx: Ctx) -> s.Job:
    """A queued job stops at once, a running one at its next step."""
    with ctx.worker.lock:
        with ctx.sessions.begin() as db:
            row = _get(db, m.Job, job_id, "job")
            if row.status not in ACTIVE:
                raise ApiError(409, "not_active", "This job has already ended.")
            queued = row.status == "queued"
            row.cancel_requested = True
        if queued:
            ctx.worker.finish(job_id, "canceled", CANCELED)
    return get_job(job_id, ctx)


# --- helpers -----------------------------------------------------------------------


def _get(db: Session, table, key, what: str):
    row = db.get(table, key)
    if row is None:
        raise not_found(what)
    return row


def _not_ready(what: str) -> ApiError:
    return ApiError(409, "not_ready", f"This {what} is not ready yet.")


def _usable_profile(db: Session, profile_id: str | None) -> None:
    if profile_id is None:
        raise ApiError(409, "no_profile", "The voice profile of this project was deleted.")
    if _get(db, m.VoiceProfile, profile_id, "voice profile").status != "ready":
        raise ApiError(409, "profile_not_ready", "This voice profile is not verified.")


def _language(db: Session, project_id: str, lang: Lang) -> m.ProjectLanguage:
    _get(db, m.Project, project_id, "project")
    return _get(db, m.ProjectLanguage, (project_id, lang.value), "language")


def _ready_language(db: Session, project_id: str, lang: Lang) -> m.ProjectLanguage:
    row = _language(db, project_id, lang)
    if row.status != "ready":
        raise _not_ready("language")
    return row


def _check_segment_id(segment_id: int) -> None:
    """Numbers too large for the database or for a file name cannot be looked up."""
    if not 0 <= segment_id < 2**31:
        raise not_found("segment")


def _segment(db: Session, project_id: str, lang: Lang, segment_id: int) -> m.Segment:
    _ready_language(db, project_id, lang)
    _check_segment_id(segment_id)
    return _get(db, m.Segment, (project_id, lang.value, segment_id), "segment")


def _output(ctx: Context, project_id: str, lang: Lang, kind: str) -> tuple[Path, str]:
    with ctx.sessions() as db:
        row = _ready_language(db, project_id, lang)
        project = _get(db, m.Project, project_id, "project")
    if kind not in row.files:
        raise not_found("file")
    folder = ctx.storage.output(project_id, lang) / row.version
    return inside(folder, row.files[kind], "file"), views.file_name(project.name, lang, kind)


def _audio(path: Path) -> FileResponse:
    media_type = mimetypes.guess_type(path.name)[0]
    return FileResponse(path, media_type=media_type, headers=NO_CACHE)


def _active_job(db: Session, *status: str, **match) -> m.Job | None:
    query = select(m.Job).filter_by(**match).where(m.Job.status.in_(status or ACTIVE))
    return db.scalars(query.limit(1)).first()


def _add_job(db: Session, **values) -> m.Job:
    job = m.Job(**values)
    db.add(job)
    db.flush()
    return job


def _join_or_add(db: Session, **values) -> m.Job:
    """A job that has not started reads the newest data, so a second one adds nothing."""
    return _active_job(db, "queued", **values) or _add_job(db, **values)


def _stop_jobs(db: Session, ctx: Context, condition) -> None:
    """Before deleting files: refuse while a job uses them, and cancel queued jobs."""
    jobs = db.scalars(select(m.Job).where(condition, m.Job.status.in_(ACTIVE))).all()
    if any(j.status == "running" for j in jobs):
        raise ApiError(409, "busy", "A job is using this. Cancel it and wait until it stops.")
    for job in jobs:
        ctx.worker.finish(job.id, "canceled", CANCELED)
