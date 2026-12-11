"""Test setup. DB tests use a separate database (vhd_test) on the dev server.

Start it with: docker compose -f compose.dev.yml up -d
"""
from __future__ import annotations

import os
from pathlib import Path

import psycopg
import pytest

ADMIN_DSN = os.environ.get("TEST_ADMIN_DSN", "postgresql://groceries:groceries@localhost:5434/groceries")
TEST_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://groceries:groceries@localhost:5434/vhd_test")
os.environ["DATABASE_URL"] = TEST_URL
os.environ["OLLAMA_URL"] = ""
os.environ["RUN_WORKER"] = "false"

FIXTURES = Path(__file__).parent / "fixtures"


def fixture_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


@pytest.fixture(scope="session")
def database():
    try:
        with psycopg.connect(ADMIN_DSN, autocommit=True) as conn:
            conn.execute("DROP DATABASE IF EXISTS vhd_test WITH (FORCE)")
            conn.execute("CREATE DATABASE vhd_test")
    except psycopg.OperationalError as e:
        pytest.skip(f"no test database server: {e}")
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(Path(__file__).parent.parent / "alembic.ini"))
    cfg.set_main_option("script_location", str(Path(__file__).parent.parent / "migrations"))
    command.upgrade(cfg, "head")
    yield


@pytest.fixture
def db(database):
    from sqlalchemy import text

    from vhd.db import SessionLocal, engine

    with engine.begin() as conn:
        conn.execute(text("TRUNCATE users, stores RESTART IDENTITY CASCADE"))
    with SessionLocal() as session:
        yield session


@pytest.fixture
def fake_pdf(monkeypatch):
    """PDF bytes `%PDF-fixture:<name>` extract to that fixture's text."""
    from vhd.services import importer

    def fake(data: bytes) -> str:
        assert data.startswith(b"%PDF-fixture:")
        return fixture_text(data.split(b":", 1)[1].decode())

    monkeypatch.setattr(importer, "pdf_to_text", fake)
    return lambda name: f"%PDF-fixture:{name}".encode()


@pytest.fixture
def client(db):
    from fastapi.testclient import TestClient

    from vhd.main import app

    c = TestClient(app)
    c.headers["X-Requested-With"] = "vhd"
    return c


@pytest.fixture
def logged_in(client):
    r = client.post("/api/auth/setup", json={"username": "anna", "password": "hemligt123"})
    assert r.status_code == 200, r.text
    return client
