"""The background job queue: one thread, one job at a time, state in the database."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from pathlib import Path

from dub import audio as au
from dub.pipeline import Pipeline
from dub.types import (
    Accent,
    Analysis,
    DubbedSegment,
    DubError,
    Lang,
    LanguageResult,
    Progress,
    Translation,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import db as m
from .storage import Storage, remove
from .views import dump_translation

log = logging.getLogger("dub_api")

MAX_ATTEMPTS = 2
ANALYSIS_SHARE = 0.2
INTERNAL = {"code": "internal_error", "message": "Something went wrong. See the server log."}
CANCELED = {"code": "canceled", "message": "Canceled."}
INTERRUPTED = {
    "code": "interrupted",
    "message": "The app stopped twice during this job, possibly from low memory. "
    "Close other apps or use a shorter file, then try again.",
}


class Canceled(Exception):
    """The user canceled the running job."""


class ShuttingDown(Exception):
    """The server is stopping; the job continues after the next start."""


class Worker:
    def __init__(
        self,
        sessions: m.SessionFactory,
        storage: Storage,
        pipeline: Pipeline,
        consent_statement: str,
        idle_unload_seconds: float,
    ):
        self.sessions, self.storage, self.pipeline = sessions, storage, pipeline
        self.consent_statement = consent_statement
        self.idle_unload_seconds = idle_unload_seconds
        # Held while a job changes state and while requests delete things a job may use.
        self.lock = threading.RLock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="dub-worker", daemon=True)

    # --- lifecycle ---------------------------------------------------------------

    def start(self) -> None:
        self._recover()
        self._thread.start()

    def stop(self, timeout: float = 10.0) -> None:
        self._stop.set()
        self._wake.set()
        self._thread.join(timeout)
        if self._thread.is_alive():  # in a long model call; a normal stop is not a failed attempt
            with self.sessions.begin() as s:
                for job in s.scalars(select(m.Job).where(m.Job.status == "running")):
                    job.attempts -= 1

    def notify(self) -> None:
        self._wake.set()

    def _recover(self) -> None:
        """Every job can be repeated, so run interrupted ones again, but only once.

        A job that ends the process each time, for example from low memory, must not loop.
        """
        with self.sessions() as s:
            left = s.scalars(select(m.Job).where(m.Job.status == "running")).all()
        for job in left:
            if job.cancel_requested:
                self.finish(job.id, "canceled", CANCELED)
            elif job.attempts >= MAX_ATTEMPTS:
                self.finish(job.id, "failed", INTERRUPTED)
            else:
                self._requeue(job.id, job.attempts)

    def _requeue(self, job_id: str, attempts: int) -> None:
        with self.lock, self.sessions.begin() as s:
            job = s.get_one(m.Job, job_id)
            job.status, job.stage, job.progress = "queued", "", 0.0
            job.message, job.attempts = "Waiting to continue after a restart", attempts
            for row in _unfinished(s, job):
                row.status, row.progress = "pending", 0.0

    def _loop(self) -> None:
        loaded = False
        while not self._stop.is_set():
            self._wake.clear()
            try:
                job = self._claim()
                if job is None:
                    if not self._wake.wait(self.idle_unload_seconds if loaded else None):
                        self.pipeline.close()  # give the memory back while nothing runs
                        loaded = False
                    continue
                loaded = True
                self._run(job)
            except Exception:
                log.exception("The worker could not update a job")
                self._stop.wait(1.0)

    def _claim(self) -> m.Job | None:
        with self.lock, self.sessions.begin() as s:
            job = s.scalars(
                select(m.Job)
                .where(m.Job.status == "queued")
                .order_by(m.Job.created_at, m.Job.id)
                .limit(1)
            ).first()
            if job:
                job.status, job.started_at, job.message = "running", m.now(), "Starting"
                job.attempts += 1
            return job

    def _run(self, job: m.Job) -> None:
        handler: Callable[[m.Job], None] = getattr(self, f"_{job.kind}")
        try:
            handler(job)
        except Canceled:
            self.finish(job.id, "canceled", CANCELED)
        except ShuttingDown:
            self._requeue(job.id, job.attempts - 1)
        except Exception as error:
            self.finish(job.id, "failed", _public(error, job))
        else:
            self.finish(job.id, "succeeded", None)

    def finish(self, job_id: str, status: str, error: dict | None) -> None:
        """End a job and update what it was working on."""
        with self.lock, self.sessions.begin() as s:
            job = s.get_one(m.Job, job_id)
            job.status, job.error, job.finished_at = status, error, m.now()
            job.cancel_requested = False
            if status == "succeeded":
                job.progress, job.message = 1.0, "Done"
                return
            job.message = error["message"]
            if job.kind == "create_profile":
                profile = s.get_one(m.VoiceProfile, job.profile_id)
                profile.status, profile.error = "failed", error
                # Nobody confirmed this voice, so do not keep it.
                remove(self.storage.profile(profile.id))
            for row in _unfinished(s, job):
                row.status, row.error = status, error
            if job.kind == "render":
                s.get_one(m.ProjectLanguage, (job.project_id, job.lang)).needs_render = True

    # --- progress ----------------------------------------------------------------

    def _check(self, job_id: str) -> None:
        if self._stop.is_set():
            raise ShuttingDown
        with self.sessions() as s:
            if s.scalar(select(m.Job.cancel_requested).where(m.Job.id == job_id)):
                raise Canceled

    def _report(self, job: m.Job, start: float = 0.0, end: float = 1.0, lang: Lang | None = None):
        def on_progress(p: Progress) -> None:
            # The last report comes after the results were saved, so let the step finish.
            if p.fraction < 1:
                self._check(job.id)
            with self.sessions.begin() as s:
                row = s.get_one(m.Job, job.id)
                row.stage, row.message = p.stage, p.message
                row.progress = start + (end - start) * p.fraction
                if lang:
                    row.lang = lang
                    s.get_one(m.ProjectLanguage, (job.project_id, lang)).progress = p.fraction

        return on_progress

    # --- jobs --------------------------------------------------------------------

    def _create_profile(self, job: m.Job) -> None:
        uploads = self.storage.profile(job.profile_id) / "uploads"
        voice = self.storage.voice(job.profile_id)
        recordings = sorted(uploads.glob("recording_*"))
        built = self.pipeline.build_profile(recordings, voice, self._report(job, 0.0, 0.8))
        report = self._report(job)
        report(Progress(stage="consent", fraction=0.8, message="Checking the consent recording"))
        consent = next(uploads.glob("consent.*"))
        match = self.pipeline.verify_consent(consent, self.consent_statement, voice)
        self._check(job.id)
        with self.sessions.begin() as s:
            profile = s.get_one(m.VoiceProfile, job.profile_id)
            profile.status = "ready"
            profile.consent_statement, profile.consent_match = self.consent_statement, match
            profile.speech_seconds = built.speech_seconds
            profile.f0_median_hz = built.f0_median_hz

    def _dub(self, job: m.Job) -> None:
        project = self._project(job)
        folder, voice = self.storage.job(project.id), self.storage.voice(project.profile_id)
        first = 0.0
        if not project.analyzed:
            first = ANALYSIS_SHARE
            analysis = self._analyze(job, project, folder, voice)
        else:
            analysis = Analysis.model_validate_json((folder / "analysis.json").read_text())
        self._add_segments(project.id, analysis)

        errors = []
        share = (1 - first) / len(job.languages)
        for i, lang in enumerate(Lang(x) for x in job.languages):
            self._check(job.id)
            with self.sessions.begin() as s:
                row = s.get_one(m.ProjectLanguage, (project.id, lang))
                if row.status == "ready":  # finished before a restart
                    continue
                row.status, row.error = "running", None
            report = self._report(job, first + share * i, first + share * (i + 1), lang)
            try:
                result = self.pipeline.dub(folder, voice, lang, Accent(project.accent), report)
                self._store_result(project.id, result, segments=True)
            except (Canceled, ShuttingDown):
                raise
            except Exception as error:
                errors.append(_public(error, job))
                with self.sessions.begin() as s:
                    row = s.get_one(m.ProjectLanguage, (project.id, lang))
                    row.status, row.error = "failed", errors[-1]
        if errors:
            raise DubError(**errors[0])

    def _analyze(self, job: m.Job, project: m.Project, folder: Path, voice: Path) -> Analysis:
        report = self._report(job, 0.0, ANALYSIS_SHARE)
        media = self.storage.project(project.id) / project.media_file
        if not project.has_source_audio:
            report(Progress(stage="separate", fraction=0.0, message="Reading the file"))
            # Browsers cannot play every upload format.
            playable = self.storage.source_audio(project.id)
            sound = ("-map", "0:a:0", *au.IN_SYNC, "-ac", 2, "-b:a", "192k")
            au.run_ffmpeg("-i", media, *sound, playable)
            with self.sessions.begin() as s:
                row = s.get_one(m.Project, project.id)
                row.has_source_audio, row.has_video = True, au.has_video(media)
        analysis = self.pipeline.analyze(media, folder, voice, report)
        with self.sessions.begin() as s:
            row = s.get_one(m.Project, project.id)
            row.analyzed, row.duration = True, analysis.duration
        return analysis

    def _regenerate(self, job: m.Job) -> None:
        project, lang = self._project(job), Lang(job.lang)
        key = (project.id, lang, job.segment_id)
        with self.sessions() as s:
            translation = Translation.model_validate(s.get_one(m.Segment, key).translation)
        made = self.pipeline.resynthesize(
            self.storage.job(project.id),
            self.storage.voice(project.profile_id),
            lang,
            job.segment_id,
            translation,
            Accent(project.accent),
            self._report(job),
        )
        with self.sessions.begin() as s:
            # The text may have been edited meanwhile. Keep that edit; it stays stale.
            _store_candidates(s.get_one(m.Segment, key), made)
            s.get_one(m.ProjectLanguage, (project.id, lang)).needs_render = True

    def _render(self, job: m.Job) -> None:
        project, lang = self._project(job), Lang(job.lang)
        self._report(job)(Progress(stage="mix", fraction=0.1, message="Mixing"))
        with self.sessions.begin() as s:
            rows = s.scalars(select(m.Segment).filter_by(project_id=project.id, lang=lang))
            selections = {r.segment_id: r.selected for r in rows if r.selected}
            # Cleared first: a choice made during the render needs another one.
            s.get_one(m.ProjectLanguage, (project.id, lang)).needs_render = False
        voice = self.storage.voice(project.profile_id) if project.profile_id else Path()
        result = self.pipeline.render(self.storage.job(project.id), voice, lang, selections)
        self._store_result(project.id, result, segments=False)

    # --- storing results -----------------------------------------------------------

    def _project(self, job: m.Job) -> m.Project:
        with self.sessions() as s:
            project = s.get_one(m.Project, job.project_id)
        if project.profile_id is None and job.kind != "render":
            raise DubError("no_profile", "The voice profile of this project was deleted.")
        return project

    def _add_segments(self, project_id: str, analysis: Analysis) -> None:
        with self.sessions.begin() as s:
            langs = s.scalars(select(m.ProjectLanguage.lang).filter_by(project_id=project_id))
            done = set(s.scalars(select(m.Segment.lang).filter_by(project_id=project_id)))
            s.add_all(
                m.Segment(
                    project_id=project_id,
                    lang=lang,
                    segment_id=seg.id,
                    start=seg.start,
                    end=seg.end,
                    budget=self.pipeline._slot(seg),
                    source_text=seg.text,
                    words=[w.model_dump() for w in seg.words],
                    prosody=seg.prosody.model_dump(),
                )
                for lang in langs
                if lang not in done
                for seg in analysis.segments
            )

    def _store_result(self, project_id: str, result: LanguageResult, segments: bool) -> None:
        version = m.new_id()[:12]
        files = self.storage.publish(project_id, result.lang, result.files, version)
        with self.sessions.begin() as s:
            row = s.get_one(m.ProjectLanguage, (project_id, result.lang))
            previous = row.version
            row.status, row.progress, row.error = "ready", 1.0, None
            row.files, row.version, row.rendered_at = files, version, m.now()
            row.metrics = result.metrics.model_dump()
            row.fit = result.fit.model_dump() if result.fit else None
            for made in result.segments if segments else []:
                segment = s.get_one(m.Segment, (project_id, result.lang, made.segment_id))
                _store_candidates(segment, made)
                segment.translation = segment.spoken
        # A request may have read the previous version just before the change above.
        self.storage.drop_old_outputs(project_id, result.lang, keep={version, previous})


def _store_candidates(segment: m.Segment, made: DubbedSegment) -> None:
    segment.spoken = dump_translation(made.translation, Lang(segment.lang), segment.budget)
    segment.candidates = [c.model_dump() for c in made.candidates]
    segment.selected = made.selected


def _unfinished(s: Session, job: m.Job) -> list[m.ProjectLanguage]:
    if job.kind != "dub":
        return []
    return list(
        s.scalars(
            select(m.ProjectLanguage).where(
                m.ProjectLanguage.project_id == job.project_id,
                m.ProjectLanguage.lang.in_(job.languages),
                m.ProjectLanguage.status.in_(["pending", "running"]),
            )
        )
    )


def _public(error: Exception, job: m.Job) -> dict:
    """What the user may see. Unexpected errors go to the log only."""
    if isinstance(error, DubError):
        return {"code": error.code, "message": error.message}
    log.error("Job %s (%s) failed", job.id, job.kind, exc_info=error)
    return INTERNAL
