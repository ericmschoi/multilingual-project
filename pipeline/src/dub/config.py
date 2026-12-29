"""Configuration and engine construction."""

from __future__ import annotations

import os
from importlib import import_module
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

DEFAULT = Path(__file__).resolve().parents[2] / "config" / "default.yaml"


class EngineSpec(BaseModel):
    use: str = Field(description="module:Class")
    args: dict[str, Any] = Field(default_factory=dict)

    def build(self) -> Any:
        module, name = self.use.split(":")
        return getattr(import_module(module), name)(**self.args)


class Settings(BaseModel):
    candidates: int = 3
    voice_match_threshold: float = 0.5  # docs/decisions/0006
    min_profile_seconds: float = 10.0
    max_input_seconds: float = 1800.0
    max_stretch: float = 1.12
    gap_use: float = Field(0.6, description="Share of the following pause a dub may use")
    max_pitch_shift: float = Field(1.0, description="Semitones")
    eq_amount: float = 0.7
    voice_conversion: bool = False
    output_lufs: float = -14.0
    output_peak_db: float = -1.0


class Config(BaseModel):
    asr: EngineSpec
    separation: EngineSpec
    vad: EngineSpec
    translation: EngineSpec
    tts: EngineSpec
    vc: EngineSpec | None = None
    judge: EngineSpec
    settings: Settings = Field(default_factory=Settings)


def load_config(path: Path | str | None = None) -> Config:
    path = Path(path or os.environ.get("DUB_CONFIG") or DEFAULT)
    return Config.model_validate(yaml.safe_load(path.read_text()))
