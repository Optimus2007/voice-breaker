"""Settings, read from the environment and .env."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]


class ConfigError(RuntimeError):
    """A required setting is missing or invalid."""


@dataclass(frozen=True)
class Settings:
    # repr=False keeps the key and the model ID out of logs and tracebacks.
    api_key: str = field(repr=False)
    tts_model: str = field(repr=False)
    max_tts_calls: int
    max_total_calls: int
    data_dir: Path = ROOT / "data"


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigError(f"{name} is not set. Copy .env.example to .env and fill it in.")
    return value


def _cap(name: str) -> int:
    value = _required(name)
    if not value.isdigit():
        raise ConfigError(f"{name} must be a whole number.")
    return int(value)


def load_settings() -> Settings:
    load_dotenv(ROOT / ".env")
    return Settings(
        api_key=_required("SARVAM_API_KEY"),
        tts_model=_required("TTS_MODEL"),
        max_tts_calls=_cap("MAX_TTS_CALLS"),
        max_total_calls=_cap("MAX_TOTAL_CALLS"),
    )
