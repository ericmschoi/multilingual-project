"""Server settings from environment variables."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Self

from pydantic import BaseModel, Field

# One sentence, so that it is quick to read and easy to check against the transcript.
CONSENT_STATEMENT = (
    "저는 지금 말하는 목소리가 본인의 것임을 확인하며, "
    "제 목소리를 본뜬 합성 음성을 만드는 데 동의합니다."
)
CONSENT_EXPLANATION = (
    "You confirm that this is your own voice, and you agree to the creation of a synthetic "
    "copy of it. The recording is compared with this sentence and with your voice recordings. "
    "Everything stays on this computer, and you can delete the voice profile at any time."
)


class Settings(BaseModel):
    data_dir: Path = Path("data/app")
    database_url: str | None = Field(None, description="Default: a SQLite file in data_dir")
    host: str = "127.0.0.1"
    port: int = 8000
    origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    hosts: list[str] = Field(
        ["127.0.0.1", "localhost", "::1"],
        description="Accepted Host headers. Blocks DNS rebinding from other web sites",
    )
    max_upload_bytes: int = 2 * 1024**3
    consent_statement: str = CONSENT_STATEMENT
    idle_unload_seconds: float = 120.0

    @classmethod
    def from_env(cls) -> Self:
        names = {
            "data_dir": "DUB_DATA_DIR",
            "database_url": "DUB_DATABASE_URL",
            "host": "DUB_API_HOST",
            "port": "DUB_API_PORT",
            "origins": "DUB_API_ORIGINS",
            "hosts": "DUB_API_ALLOWED_HOSTS",
            "max_upload_bytes": "DUB_MAX_UPLOAD_BYTES",
            "consent_statement": "DUB_CONSENT_STATEMENT",
        }
        values: dict = {k: os.environ[v] for k, v in names.items() if os.environ.get(v)}
        for key in ("origins", "hosts"):
            if key in values:
                values[key] = [x.strip().rstrip("/") for x in values[key].split(",") if x.strip()]
        return cls.model_validate(values)

    @property
    def root(self) -> Path:
        return self.data_dir.expanduser().resolve()

    @property
    def db_url(self) -> str:
        return self.database_url or f"sqlite:///{self.root / 'app.db'}"
