"""Database tables. Only portable column types, so PostgreSQL works too."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    Engine,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    Text,
    TypeDecorator,
    create_engine,
    event,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

SessionFactory = sessionmaker[Session]


def new_id() -> str:
    return uuid.uuid4().hex


def now() -> datetime:
    return datetime.now(UTC)


class UTCDateTime(TypeDecorator):
    """SQLite drops the time zone, so store UTC and put it back when reading."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return value.astimezone(UTC) if value else None

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class Base(DeclarativeBase):
    type_annotation_map = {
        datetime: UTCDateTime,
        dict[str, Any]: JSON(none_as_null=True),
        list[Any]: JSON(none_as_null=True),
    }


class VoiceProfile(Base):
    __tablename__ = "voice_profiles"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20))
    is_demo: Mapped[bool] = mapped_column(default=False)
    consent_statement: Mapped[str | None] = mapped_column(Text)
    consent_match: Mapped[float | None]
    speech_seconds: Mapped[float | None]
    f0_median_hz: Mapped[float | None]
    error: Mapped[dict[str, Any] | None]
    created_at: Mapped[datetime] = mapped_column(default=now)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    profile_id: Mapped[str | None] = mapped_column(
        ForeignKey("voice_profiles.id", ondelete="SET NULL")
    )
    name: Mapped[str] = mapped_column(String(200))
    accent: Mapped[str] = mapped_column(String(20))
    media_file: Mapped[str] = mapped_column(String(50))
    has_video: Mapped[bool] = mapped_column(default=False)
    has_source_audio: Mapped[bool] = mapped_column(default=False)
    duration: Mapped[float | None]
    analyzed: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=now)


class ProjectLanguage(Base):
    """State and results of one language, so the worker and requests update separate rows."""

    __tablename__ = "project_languages"

    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True
    )
    lang: Mapped[str] = mapped_column(String(5), primary_key=True)
    position: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    progress: Mapped[float] = mapped_column(default=0.0)
    error: Mapped[dict[str, Any] | None]
    metrics: Mapped[dict[str, Any] | None]
    fit: Mapped[dict[str, Any] | None]
    files: Mapped[dict[str, Any] | None]
    version: Mapped[str | None] = mapped_column(String(32))
    needs_render: Mapped[bool] = mapped_column(default=False)
    rendered_at: Mapped[datetime | None]


class Segment(Base):
    __tablename__ = "segments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "lang"],
            ["project_languages.project_id", "project_languages.lang"],
            ondelete="CASCADE",
        ),
    )

    project_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    lang: Mapped[str] = mapped_column(String(5), primary_key=True)
    segment_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    start: Mapped[float]
    end: Mapped[float]
    budget: Mapped[float]  # seconds a dub may take
    source_text: Mapped[str] = mapped_column(Text)
    words: Mapped[list[Any]]
    prosody: Mapped[dict[str, Any]]
    translation: Mapped[dict[str, Any] | None]
    spoken: Mapped[dict[str, Any] | None]  # the translation the candidates were made from
    candidates: Mapped[list[Any]] = mapped_column(default=list)  # with metrics and scores
    selected: Mapped[str | None] = mapped_column(String(32))

    @property
    def stale(self) -> bool:
        def content(t: dict | None):
            return t and (t["text"], t["emphasis"])

        return content(self.translation) != content(self.spoken)


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)
    stage: Mapped[str] = mapped_column(String(40), default="")
    progress: Mapped[float] = mapped_column(default=0.0)
    message: Mapped[str] = mapped_column(Text, default="")
    cancel_requested: Mapped[bool] = mapped_column(default=False)
    attempts: Mapped[int] = mapped_column(default=0)
    profile_id: Mapped[str | None] = mapped_column(
        ForeignKey("voice_profiles.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[str | None] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    lang: Mapped[str | None] = mapped_column(String(5))
    segment_id: Mapped[int | None]
    languages: Mapped[list[Any] | None]  # targets of a dub job
    error: Mapped[dict[str, Any] | None]
    created_at: Mapped[datetime] = mapped_column(default=now, index=True)
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]


def open_database(url: str) -> tuple[Engine, SessionFactory]:
    engine = create_engine(url)
    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def _configure(connection, _):
            for pragma in ("journal_mode=WAL", "busy_timeout=10000", "foreign_keys=ON"):
                connection.execute(f"PRAGMA {pragma}")

    Base.metadata.create_all(engine)
    return engine, sessionmaker(engine, expire_on_commit=False)
