"""Add a demo voice. For local scripts only; no route can create one."""

from __future__ import annotations

import shutil
from pathlib import Path

from dub.pipeline import Pipeline
from sqlalchemy import select

from . import db as m
from .settings import Settings
from .storage import Storage, remove


def register_demo_profile(profile_dir: Path, name: str, settings: Settings | None = None) -> str:
    """Copy a folder made by Pipeline.build_profile and return the profile id.

    A demo profile has no consent recording, so use only synthetic voices or public samples whose
    license allows it. Calling this again with the same name replaces the files.
    """
    settings = settings or Settings.from_env()
    built = Pipeline.load_profile(profile_dir)
    settings.root.mkdir(parents=True, exist_ok=True, mode=0o700)
    storage = Storage(settings.root)
    engine, sessions = m.open_database(settings.db_url)
    try:
        with sessions.begin() as s:
            row = s.scalars(select(m.VoiceProfile).filter_by(name=name, is_demo=True)).first()
            if row is None:
                row = m.VoiceProfile(id=m.new_id(), name=name, is_demo=True)
                s.add(row)
            row.status = "ready"
            row.speech_seconds, row.f0_median_hz = built.speech_seconds, built.f0_median_hz
            remove(storage.voice(row.id))
            shutil.copytree(profile_dir, storage.voice(row.id))
            return row.id
    finally:
        engine.dispose()
