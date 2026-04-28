from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:
    from dotenv import load_dotenv
except Exception:  # pragma: no cover
    load_dotenv = None


def _load_env() -> None:
    if load_dotenv:
        project_root = Path(__file__).resolve().parents[1]
        load_dotenv(project_root / ".env", override=False)


def _get_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return int(raw)


@dataclass(frozen=True)
class Settings:
    data_root: Path
    sqlite_db_path: Path
    amap_web_service_key: str | None
    internal_api_host: str
    internal_api_port: int
    ui_host: str
    ui_port: int
    log_level: str

    @property
    def media_root(self) -> Path:
        return self.data_root / "media"

    @property
    def upload_root(self) -> Path:
        return self.data_root / "uploads"

    def ensure_dirs(self) -> None:
        for path in [
            self.data_root,
            self.media_root,
            self.upload_root,
            self.sqlite_db_path.parent,
        ]:
            path.mkdir(parents=True, exist_ok=True)


def get_settings() -> Settings:
    _load_env()
    data_root = Path(os.getenv("MOMENT_LOG_DATA_ROOT", "data"))
    return Settings(
        data_root=data_root,
        sqlite_db_path=Path(os.getenv("MOMENT_LOG_SQLITE_DB_PATH", str(data_root / "metadata" / "moment_log.sqlite3"))),
        amap_web_service_key=os.getenv("AMAP_WEB_SERVICE_KEY") or None,
        internal_api_host=os.getenv("MOMENT_LOG_INTERNAL_API_HOST", "127.0.0.1"),
        internal_api_port=_get_int("MOMENT_LOG_INTERNAL_API_PORT", 8765),
        ui_host=os.getenv("MOMENT_LOG_UI_HOST", "127.0.0.1"),
        ui_port=_get_int("MOMENT_LOG_UI_PORT", 8501),
        log_level=os.getenv("MOMENT_LOG_LOG_LEVEL", "INFO"),
    )
