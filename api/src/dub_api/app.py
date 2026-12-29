"""Application setup."""

from __future__ import annotations

import fcntl
from collections.abc import Iterator
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path

from dub.config import load_config
from dub.pipeline import Pipeline
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import errors
from .db import open_database
from .guard import Guard
from .routes import Context, router
from .schemas import ErrorBody
from .settings import Settings
from .storage import Storage
from .worker import Worker


@contextmanager
def _only_server(root: Path) -> Iterator[None]:
    """Two servers on one data folder would run the same jobs twice."""
    with (root / "server.lock").open("w") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RuntimeError(f"Another API server is already using {root}.") from None
        yield


def create_app(settings: Settings | None = None, pipeline: Pipeline | None = None) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        with _only_server(settings.root):
            engine, sessions = open_database(settings.db_url)
            storage = Storage(settings.root)
            dubbing = pipeline or Pipeline(load_config())
            worker = Worker(
                sessions, storage, dubbing, settings.consent_statement, settings.idle_unload_seconds
            )
            app.state.context = Context(settings, sessions, storage, dubbing, worker)
            worker.start()
            yield
            worker.stop()
            engine.dispose()

    app = FastAPI(
        title="Dubbing API",
        version="0.1.0",
        description="Dubs a Korean recording into other languages in the speaker's own voice.",
        generate_unique_id_function=lambda route: route.name,
        responses={"default": {"model": ErrorBody, "description": "Error"}},
        lifespan=lifespan,
    )
    errors.install(app)
    app.include_router(router)
    app.add_middleware(Guard, settings=settings)
    # Added last, so it is outermost and refusals also carry CORS headers.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "Range"],
        expose_headers=["Accept-Ranges", "Content-Disposition", "Content-Length", "Content-Range"],
    )
    return app
