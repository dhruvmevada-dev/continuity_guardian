"""Application configuration: file locations, user-editable defaults and logging."""

from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

APP_NAME = "Continuity Guardian"
APP_VERSION = "2.0.0"
ROOT_DIR = Path(__file__).resolve().parent

SUPPORTED_EXTENSIONS = ("mp4", "mov", "avi", "mkv")
# Vision models offered even when not installed yet, with approximate download sizes.
SUGGESTED_MODELS = {
    "gemma3:4b": "3.3 GB",
    "qwen3-vl:2b": "1.9 GB",
    "qwen3-vl:4b": "3.3 GB",
    "qwen2.5vl:3b": "3.2 GB",
}

logger = logging.getLogger(__name__)


def data_dir() -> Path:
    """Folder for the database, evidence, temporary uploads and logs."""
    return Path(os.environ.get("CONTINUITY_DATA_DIR") or ROOT_DIR / "data").resolve()


def _default_host() -> str:
    host = os.environ.get("OLLAMA_HOST", "").strip()
    # OLLAMA_HOST is often a *bind* address such as 0.0.0.0, which is not a usable client URL.
    if not host or "0.0.0.0" in host:
        return "http://localhost:11434"
    return host if "://" in host else f"http://{host}"


class AppSettings(BaseModel):
    """Defaults applied to new analyses. Persisted to ``<data dir>/settings.json``."""

    model_config = ConfigDict(protected_namespaces=())  # allows the name "model_name"

    ollama_host: str = Field(default_factory=_default_host)
    model_name: str = "qwen3-vl:2b"
    interval_sec: float = Field(default=2.0, ge=0.5, le=10.0)
    max_width: int = Field(default=720, ge=320, le=1280)
    timeout_sec: int = Field(default=180, ge=15, le=900)
    max_retries: int = Field(default=1, ge=0, le=5)
    skip_unchanged: bool = True
    verify_nearby: bool = False

    @field_validator("ollama_host")
    @classmethod
    def _valid_host(cls, value: str) -> str:
        value = value.strip().rstrip("/")
        parsed = urlparse(value)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError("Enter a full address such as http://localhost:11434")
        return value

    @property
    def is_local_host(self) -> bool:
        return urlparse(self.ollama_host).hostname in ("localhost", "127.0.0.1", "::1")


def _settings_path() -> Path:
    return data_dir() / "settings.json"


def load_settings() -> AppSettings:
    path = _settings_path()
    if not path.exists():
        return AppSettings()
    try:
        return AppSettings.model_validate_json(path.read_text(encoding="utf-8"))
    except (ValidationError, ValueError, OSError) as exc:
        logger.warning("Ignoring unreadable settings file %s: %s", path, exc)
        return AppSettings()


def save_settings(settings: AppSettings) -> None:
    path = _settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(settings.model_dump_json(indent=2), encoding="utf-8")


def setup_logging() -> None:
    """Attach a rotating file log. Safe to call on every Streamlit rerun."""
    root = logging.getLogger()
    if any(getattr(h, "_continuity_guardian", False) for h in root.handlers):
        return
    log_dir = data_dir() / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        log_dir / "app.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8"
    )
    handler._continuity_guardian = True
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root.addHandler(handler)
    for name in ("core", "ai", "storage", "config"):
        logging.getLogger(name).setLevel(logging.INFO)
