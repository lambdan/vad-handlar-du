"""Background worker for AI jobs: parsing queued receipts and categorising products.

Runs as a daemon thread inside the app process. Jobs live in the database
(source_files.status = 'queued'), so nothing is lost on restart.
"""
from __future__ import annotations

import logging
import threading

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..config import settings
from ..db import SessionLocal
from ..models import Product, SourceFile
from . import ai
from .categories import ai_categorize
from .importer import process_with_ai

log = logging.getLogger(__name__)
_stop = threading.Event()
_wake = threading.Event()
CATEGORY_BATCH = 40


def wake() -> None:
    _wake.set()


def _next_job(db: Session) -> SourceFile | None:
    sf = db.scalar(
        select(SourceFile).where(SourceFile.status == "queued").order_by(SourceFile.id)
        .limit(1).with_for_update(skip_locked=True)
    )
    if sf:
        sf.status = "processing"
        db.commit()
    return sf


def run_once() -> bool:
    """Do one unit of work. Returns True if something was done."""
    if not ai.available():
        return False
    with SessionLocal() as db:
        sf = _next_job(db)
        if sf:
            try:
                process_with_ai(db, sf)
                db.commit()
            except Exception:
                db.rollback()
                log.exception("AI job for source file %s crashed", sf.id)
                db.execute(update(SourceFile).where(SourceFile.id == sf.id)
                           .values(status="failed", message="Internt fel vid AI-tolkning"))
                db.commit()
            return True
        batch = list(db.scalars(
            select(Product).where(Product.category_id.is_(None), Product.category_source.is_(None))
            .order_by(Product.id).limit(CATEGORY_BATCH)
        ))
        if batch:
            ai_categorize(db, batch)
            for p in batch:
                if p.category_id is None:
                    p.category_source = "tried"
            db.commit()
            return True
    return False


def _loop() -> None:
    log.info("AI worker started (model %s at %s)", settings.ollama_model, settings.ollama_url)
    while not _stop.is_set():
        try:
            busy = run_once()
        except Exception:
            log.exception("worker iteration failed")
            busy = False
        if not busy:
            _wake.wait(timeout=10)
            _wake.clear()


def start() -> threading.Thread | None:
    if not settings.ollama_url or not settings.run_worker:
        return None
    with SessionLocal() as db:  # recover jobs interrupted by a restart
        db.execute(update(SourceFile).where(SourceFile.status == "processing")
                   .values(status="queued"))
        db.commit()
    t = threading.Thread(target=_loop, name="ai-worker", daemon=True)
    t.start()
    return t


def stop() -> None:
    _stop.set()
    _wake.set()
