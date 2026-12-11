from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: _env(
        "DATABASE_URL", "postgresql+psycopg://groceries:groceries@localhost:5434/groceries"))
    static_dir: str = field(default_factory=lambda: _env("STATIC_DIR", ""))
    cookie_secure: bool = field(default_factory=lambda: _env("COOKIE_SECURE", "false").lower() == "true")
    session_days: int = field(default_factory=lambda: int(_env("SESSION_DAYS", "30")))
    # Folder scanned for new receipts: WATCH_DIR/<username>/**/*.pdf. Empty = off.
    watch_dir: str = field(default_factory=lambda: _env("WATCH_DIR", ""))
    watch_interval: int = field(default_factory=lambda: int(_env("WATCH_INTERVAL", "60")))


settings = Settings()
