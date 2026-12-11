from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: _env(
        "DATABASE_URL", "postgresql+psycopg://groceries:groceries@localhost:5434/groceries"))
    # Empty = AI features off.
    ollama_url: str = field(default_factory=lambda: _env("OLLAMA_URL"))
    ollama_model: str = field(default_factory=lambda: _env("OLLAMA_MODEL", "qwen2.5:7b-instruct"))
    # "fallback": rules first, AI for unknown/unreconciled receipts. "always": AI for everything.
    ai_parse_mode: str = field(default_factory=lambda: _env("AI_PARSE_MODE", "fallback"))
    static_dir: str = field(default_factory=lambda: _env("STATIC_DIR", ""))
    cookie_secure: bool = field(default_factory=lambda: _env("COOKIE_SECURE", "false").lower() == "true")
    session_days: int = field(default_factory=lambda: int(_env("SESSION_DAYS", "30")))
    run_worker: bool = field(default_factory=lambda: _env("RUN_WORKER", "true").lower() == "true")


settings = Settings()
