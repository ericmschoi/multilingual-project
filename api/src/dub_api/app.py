"""Application setup."""

from __future__ import annotations

from fastapi import FastAPI

from .routes import router
from .schemas import ErrorBody


def create_app() -> FastAPI:
    app = FastAPI(
        title="Dubbing API",
        version="0.1.0",
        description="Dubs a Korean recording into other languages in the speaker's own voice.",
        generate_unique_id_function=lambda route: route.name,
        responses={"default": {"model": ErrorBody, "description": "Error"}},
    )
    app.include_router(router)
    return app
