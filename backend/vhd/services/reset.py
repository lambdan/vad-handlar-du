"""Factory reset: drop every table and run the migrations again, as on a new install."""
from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from ..db import engine
from ..models import Base


def _alembic_ini() -> Path:
    for base in (Path(__file__).resolve().parents[2], Path.cwd()):
        if (base / "alembic.ini").is_file():
            return base / "alembic.ini"
    raise FileNotFoundError("alembic.ini")


def factory_reset() -> None:
    with engine.begin() as conn:
        Base.metadata.drop_all(conn)
        conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
    engine.dispose()
    ini = _alembic_ini()
    cfg = Config(str(ini))
    cfg.set_main_option("script_location", str(ini.parent / "migrations"))
    command.upgrade(cfg, "head")
