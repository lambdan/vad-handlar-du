"""Import receipts dropped into a watched folder: WATCH_DIR/**/*.pdf, any depth.

Files are polled, not watched with inotify, because change events don't
reach containers reliably from macOS or network mounts.

Files are never moved or deleted, so the folder can be mounted read-only.
Every file seen is recorded in watched_files: unchanged files are skipped
without reading them, and a receipt deleted in the app is not imported again.
"""
from __future__ import annotations

import hashlib
import logging
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import SessionLocal
from ..models import Receipt, User, WatchedFile
from . import auth, importer, notify

log = logging.getLogger(__name__)
_stop = threading.Event()
SETTLE_SECONDS = 10  # skip files modified more recently than this (still being copied)


@dataclass
class ScanResult:
    imported: dict[str, int] = field(default_factory=dict)  # status -> count
    summaries: list[str] = field(default_factory=list)  # one line per file read

    def add(self, status: str, summary: str) -> None:
        self.imported[status] = self.imported.get(status, 0) + 1
        self.summaries.append(summary)


def _pdfs(folder: Path):
    for p in sorted(folder.rglob("*")):
        if p.suffix.lower() == ".pdf" and p.is_file() and not p.name.startswith("."):
            yield p


def scan(db: Session, folder: Path, user: User, now: float | None = None) -> ScanResult:
    res = ScanResult()
    now = time.time() if now is None else now
    seen = {w.path: w for w in db.scalars(select(WatchedFile).where(WatchedFile.user_id == user.id))}
    seen_hashes = {w.sha256 for w in seen.values()}
    for p in _pdfs(folder):
        rel = p.relative_to(folder).as_posix()
        try:
            st = p.stat()
        except OSError:
            continue
        if now - st.st_mtime < SETTLE_SECONDS:
            continue
        w = seen.get(rel)
        if w and w.size == st.st_size and w.mtime_ns == st.st_mtime_ns:
            continue
        try:
            data = p.read_bytes()
        except OSError as e:
            log.warning("Cannot read %s: %s", p, e)
            continue
        sha = hashlib.sha256(data).hexdigest()
        if w is None:
            w = WatchedFile(user_id=user.id, path=rel, sha256=sha)
            db.add(w)
            seen[rel] = w
        w.size, w.mtime_ns, w.sha256 = st.st_size, st.st_mtime_ns, sha
        if sha in seen_hashes:
            db.commit()
            continue  # touched but unchanged, or a copy of a file already seen
        seen_hashes.add(sha)
        r = importer.import_file(db, user, rel, data)
        res.add(r.status, _summary(db, r))
        db.commit()
    db.commit()
    return res


def _summary(db: Session, r: importer.ImportResult) -> str:
    receipt = db.get(Receipt, r.receipt_id) if r.receipt_id else None
    if receipt is None:
        return f"{r.filename}: {r.message or r.status}"
    total = f"{receipt.total_ore / 100:.2f}".replace(".", ",")
    what = f"{receipt.store.name}, {receipt.purchased_at:%Y-%m-%d}, {total} kr"
    label = {"ok": "", "review": " (behöver granskas)", "duplicate": " (fanns redan)"}
    return what + label.get(r.status, f" ({r.status})")


def _notify(user: User, r: ScanResult) -> None:
    n = len(r.summaries)
    try:
        notify.send(user, "Nytt kvitto" if n == 1 else f"{n} nya kvitton", "\n".join(r.summaries))
    except notify.NotifyError as e:
        log.warning("Pushover notification failed: %s", e)


def scan_once(folder: Path) -> ScanResult | None:
    """Scan for the instance's account. None until the account is created."""
    with SessionLocal() as db:
        user = auth.the_user(db)
        if user is None:
            return None
        try:
            r = scan(db, folder, user)
        except Exception:
            db.rollback()
            log.exception("Scanning the import folder failed")
            return None
        if r.imported:
            log.info("Import folder: %s", r.imported)
            _notify(user, r)
        return r


def _loop() -> None:
    root = Path(settings.watch_dir)
    log.info("Watching %s every %ss", root, settings.watch_interval)
    while not _stop.is_set():
        if root.is_dir():
            scan_once(root)
        else:
            log.warning("Import folder %s does not exist", root)
        _stop.wait(settings.watch_interval)


def start() -> threading.Thread | None:
    if not settings.watch_dir:
        return None
    _stop.clear()
    t = threading.Thread(target=_loop, name="import-watcher", daemon=True)
    t.start()
    return t


def stop() -> None:
    _stop.set()
