"""Convert database rows to response bodies."""

from __future__ import annotations

from dub.engines.translate import spoken_seconds
from dub.types import Lang, Translation
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import db as m
from . import schemas as s
from .storage import Storage


def dump_translation(t: Translation, lang: Lang, budget: float) -> dict:
    ratio = round(spoken_seconds(t.text, lang) / max(budget, 0.1), 2)
    return {**t.model_dump(by_alias=True), "length_ratio": ratio}


def job(row: m.Job) -> s.Job:
    return s.Job.model_validate(row, from_attributes=True)


def _latest_job(db: Session, kind: s.JobKind, **owner: str) -> m.Job | None:
    query = select(m.Job).filter_by(kind=kind, **owner).order_by(m.Job.created_at.desc())
    return db.scalars(query.limit(1)).first()


def profile(db: Session, row: m.VoiceProfile) -> s.Profile:
    made_by = _latest_job(db, s.JobKind.CREATE_PROFILE, profile_id=row.id)
    ready = row.status == s.ProfileStatus.READY
    return s.Profile(
        id=row.id,
        name=row.name,
        status=row.status,
        is_demo=row.is_demo,
        speech_seconds=row.speech_seconds,
        f0_median_hz=row.f0_median_hz,
        consent_match=row.consent_match,
        audio_url=f"/api/profiles/{row.id}/audio" if ready else None,
        error=row.error,
        job=job(made_by) if made_by else None,
        created_at=row.created_at,
    )


def _project_status(row: m.Project, latest: m.Job | None, ready: bool) -> s.ProjectStatus:
    if latest and latest.status == "queued":
        return s.ProjectStatus.QUEUED
    if latest and latest.status == "running":
        return s.ProjectStatus.DUBBING if row.analyzed else s.ProjectStatus.ANALYZING
    if ready:
        return s.ProjectStatus.READY
    if latest and latest.status == "canceled":
        return s.ProjectStatus.CANCELED
    return s.ProjectStatus.FAILED


def languages(db: Session, project_id: str) -> list[m.ProjectLanguage]:
    query = select(m.ProjectLanguage).filter_by(project_id=project_id)
    return list(db.scalars(query.order_by(m.ProjectLanguage.position)))


def project(db: Session, row: m.Project) -> s.Project:
    latest = _latest_job(db, s.JobKind.DUB, project_id=row.id)
    langs = languages(db, row.id)
    status = _project_status(row, latest, any(x.status == "ready" for x in langs))
    return s.Project(
        id=row.id,
        name=row.name,
        status=status,
        accent=row.accent,
        profile_id=row.profile_id,
        duration=row.duration,
        has_video=row.has_video,
        source_audio_url=f"/api/projects/{row.id}/source" if row.has_source_audio else None,
        languages=[
            s.LanguageState(
                lang=x.lang,
                status=x.status,
                progress=x.progress,
                fit=x.fit,
                needs_render=x.needs_render,
                error=x.error,
            )
            for x in langs
        ],
        job=job(latest) if latest else None,
        error=latest.error if latest and latest.status == "failed" else None,
        created_at=row.created_at,
    )


def _language_url(project_id: str, lang: str) -> str:
    return f"/api/projects/{project_id}/languages/{lang}"


def segment(row: m.Segment) -> s.SegmentDetail:
    base = f"{_language_url(row.project_id, row.lang)}/segments/{row.segment_id}"
    ranked = sorted(row.candidates, key=lambda c: c["score"], reverse=True)
    return s.SegmentDetail(
        id=row.segment_id,
        start=row.start,
        end=row.end,
        source_text=row.source_text,
        words=row.words,
        prosody=row.prosody,
        source_audio_url=f"/api/projects/{row.project_id}/segments/{row.segment_id}/source",
        translation=row.translation,
        stale=row.stale,
        candidates=[
            s.CandidateDetail(**c, audio_url=f"{base}/candidates/{c['id']}/audio") for c in ranked
        ],
        selected=row.selected,
    )


def segments(db: Session, project_id: str, lang: Lang) -> list[m.Segment]:
    query = select(m.Segment).filter_by(project_id=project_id, lang=lang)
    return list(db.scalars(query.order_by(m.Segment.segment_id)))


def file_name(project_name: str, lang: str, kind: str) -> str:
    return f"{project_name}_{lang}.{kind}"


def report(
    db: Session, storage: Storage, owner: m.Project, row: m.ProjectLanguage
) -> s.LanguageReport:
    base = _language_url(owner.id, row.lang)
    folder = storage.output(owner.id, row.lang) / row.version
    items = []
    for seg in segments(db, owner.id, Lang(row.lang)):
        chosen = next((c for c in seg.candidates if c["id"] == seg.selected), None)
        items.append(
            s.SegmentReport(
                segment_id=seg.segment_id,
                start=seg.start,
                end=seg.end,
                source_text=seg.source_text,
                translation=seg.translation["text"],
                score=chosen["score"] if chosen else None,
                metrics=chosen["metrics"] if chosen else {},
                stale=seg.stale,
            )
        )
    return s.LanguageReport(
        lang=row.lang,
        metrics=row.metrics,
        fit=row.fit,
        segments=items,
        audio_url=f"{base}/audio?v={row.version}",
        downloads=[
            s.Download(
                kind=kind,
                file_name=file_name(owner.name, row.lang, kind),
                size=(folder / name).stat().st_size,
                url=f"{base}/files/{kind}?v={row.version}",
            )
            for kind, name in row.files.items()
        ],
        needs_render=row.needs_render,
        rendered_at=row.rendered_at,
    )
