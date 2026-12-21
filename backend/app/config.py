from __future__ import annotations

import os
import secrets
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="OPSDOCK_", env_file=".env", extra="ignore")

    app_name: str = "OpsDock"
    version: str = "0.4.3"
    data_dir: str = str(REPO_ROOT / "data")
    secret_key: str = ""
    admin_passcode: str = ""
    tz: str = "Asia/Shanghai"
    port: int = 8080
    log_level: str = "INFO"
    session_ttl_days: int = 7
    database_url: str = ""
    frontend_dist: str = str(REPO_ROOT / "frontend" / "dist")
    templates_dir: str = str(REPO_ROOT / "templates" / "commands")

    @property
    def data_path(self) -> Path:
        return Path(self.data_dir).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()


def ensure_dirs(s: Settings | None = None) -> Path:
    s = s or get_settings()
    root = s.data_path
    for sub in ("", "uploads/icons", "cache/favicon", "reports", "backups"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    return root


def resolved_database_url(s: Settings | None = None) -> str:
    s = s or get_settings()
    url = s.database_url or os.environ.get("DATABASE_URL", "")
    if url:
        return url
    db_file = (s.data_path / "opsdock.db").as_posix()
    return f"sqlite:///{db_file}"


_secret_cache: dict[str, bytes] = {}


def load_or_create_secret(s: Settings | None = None) -> bytes:
    s = s or get_settings()
    if s.secret_key:
        return s.secret_key.encode("utf-8")
    ensure_dirs(s)
    key_file = s.data_path / "secret.key"
    cache_key = str(key_file)
    if cache_key in _secret_cache:
        return _secret_cache[cache_key]
    if key_file.exists():
        value = key_file.read_text(encoding="utf-8").strip()
    else:
        value = secrets.token_urlsafe(48)
        key_file.write_text(value, encoding="utf-8")
        try:
            os.chmod(key_file, 0o600)
        except OSError:
            pass
    _secret_cache[cache_key] = value.encode("utf-8")
    return _secret_cache[cache_key]
