"""Turning uploaded PDFs into receipts.

Every upload becomes a SourceFile. Known formats are parsed straight away with
the rule-based parsers. Unknown formats (and receipts that don't add up) are
queued for the AI worker when Ollama is configured.
"""
from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import (
    LineDiscount, Receipt, ReceiptAdjustment, ReceiptLine, SourceFile, Store, User,
)
from ..parsing import ExtractError, ParsedReceipt, ParseError, detect, parse_rules, pdf_to_text
from ..parsing.llm import parse_llm
from . import ai
from . import products as product_svc
from .categories import categories_by_slug

log = logging.getLogger(__name__)
PARSER_VERSION = 1


@dataclass
class ImportResult:
    filename: str
    status: str  # ok | review | duplicate | queued | failed
    message: str | None = None
    receipt_id: int | None = None
    source_file_id: int | None = None


def ore(v: Decimal) -> int:
    return int((v * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _store(db: Session, chain: str, name: str) -> Store:
    s = db.scalar(select(Store).where(Store.chain == chain, Store.name == name))
    if not s:
        s = Store(chain=chain, name=name)
        db.add(s)
        db.flush()
    return s


def save_receipt(db: Session, user_id: int, parsed: ParsedReceipt,
                 source_file_id: int | None) -> Receipt:
    """Insert a parsed receipt. The caller checks for duplicates first."""
    r = Receipt(
        user_id=user_id,
        store_id=_store(db, parsed.chain, parsed.store).id,
        source_file_id=source_file_id,
        external_id=parsed.external_id,
        purchased_at=parsed.purchased_at,
        total_ore=ore(parsed.total),
        computed_ore=ore(parsed.computed_total),
        format=parsed.format,
        parser_version=PARSER_VERSION,
        status="ok" if parsed.reconciles else "review",
    )
    cache: dict = {}
    pant = categories_by_slug(db).get("pant")
    for i, l in enumerate(parsed.lines):
        product = product_svc.product_for_raw(db, user_id, l.name, cache)
        line = ReceiptLine(
            line_no=i,
            raw_name=product_svc.normalize_raw(l.name),
            product_id=product.id,
            qty=l.qty,
            unit=l.unit,
            unit_price_ore=ore(l.effective_unit_price),
            amount_ore=ore(l.amount),
            net_ore=ore(l.net),
            is_deposit=pant is not None and product.category_id == pant.id,
        )
        line.discounts = [LineDiscount(label=d.label, amount_ore=ore(d.amount),
                                       informational=d.informational) for d in l.discounts]
        r.lines.append(line)
    r.adjustments = [ReceiptAdjustment(label=a.label, amount_ore=ore(a.amount))
                     for a in parsed.adjustments]
    db.add(r)
    db.flush()
    return r


def _finish(sf: SourceFile, status: str, message: str | None = None) -> None:
    sf.status = status
    sf.message = message
    sf.processed_at = datetime.now(UTC)


def _store_parsed(db: Session, sf: SourceFile, parsed: ParsedReceipt) -> ImportResult:
    existing = db.scalar(select(Receipt).where(
        Receipt.user_id == sf.user_id, Receipt.external_id == parsed.external_id))
    if existing:
        _finish(sf, "duplicate", f"Kvittot finns redan ({parsed.store}, {parsed.purchased_at:%Y-%m-%d})")
        return ImportResult(sf.filename, "duplicate", sf.message, existing.id, sf.id)
    r = save_receipt(db, sf.user_id, parsed, sf.id)
    if r.status == "ok":
        _finish(sf, "done")
    else:
        _finish(sf, "done", f"Raderna summerar till {parsed.computed_total} kr men kvittot säger "
                            f"{parsed.total} kr")
    return ImportResult(sf.filename, r.status, sf.message, r.id, sf.id)


def process(db: Session, sf: SourceFile, allow_ai_queue: bool = True) -> ImportResult:
    """Parse a source file with the rules. Queue it for the AI when that helps."""
    text = sf.text or ""
    want_ai = allow_ai_queue and ai.available()
    if settings.ai_parse_mode == "always" and want_ai:
        sf.status = "queued"
        return ImportResult(sf.filename, "queued", "Väntar på AI-tolkning", None, sf.id)
    if detect(text) is None:
        if want_ai:
            sf.status = "queued"
            return ImportResult(sf.filename, "queued", "Okänt format, väntar på AI-tolkning",
                                None, sf.id)
        _finish(sf, "failed", "Okänt kvittoformat")
        return ImportResult(sf.filename, "failed", sf.message, None, sf.id)
    try:
        parsed = parse_rules(text)
    except ParseError as e:
        if want_ai:
            sf.status = "queued"
            return ImportResult(sf.filename, "queued", "Väntar på AI-tolkning", None, sf.id)
        _finish(sf, "failed", f"Kunde inte tolka kvittot: {e}")
        return ImportResult(sf.filename, "failed", sf.message, None, sf.id)
    if not parsed.reconciles and want_ai:
        sf.status = "queued"
        return ImportResult(sf.filename, "queued", "Summan stämmer inte, väntar på AI-tolkning",
                            None, sf.id)
    return _store_parsed(db, sf, parsed)


def import_file(db: Session, user: User, filename: str, data: bytes) -> ImportResult:
    sha = hashlib.sha256(data).hexdigest()
    if db.scalar(select(SourceFile.id).where(SourceFile.user_id == user.id, SourceFile.sha256 == sha)):
        return ImportResult(filename, "duplicate", "Filen är redan uppladdad")
    sf = SourceFile(user_id=user.id, sha256=sha, filename=filename[:255], data=data, status="queued")
    db.add(sf)
    db.flush()
    try:
        sf.text = pdf_to_text(data)
    except ExtractError as e:
        _finish(sf, "failed", f"Kunde inte läsa PDF:en: {e}")
        return ImportResult(filename, "failed", sf.message, None, sf.id)
    return process(db, sf)


def process_with_ai(db: Session, sf: SourceFile) -> ImportResult:
    """Worker step: parse with the LLM, fall back to the rule result for review."""
    text = sf.text or ""
    rule_result: ParsedReceipt | None = None
    if detect(text):
        try:
            rule_result = parse_rules(text)
        except ParseError:
            rule_result = None
    if rule_result and rule_result.reconciles and settings.ai_parse_mode != "always":
        return _store_parsed(db, sf, rule_result)
    try:
        ai = parse_llm(text, settings.ollama_url, settings.ollama_model)
    except ParseError as e:
        log.warning("AI parse failed for source file %s: %s", sf.id, e)
        if rule_result:
            return _store_parsed(db, sf, rule_result)
        _finish(sf, "failed", str(e))
        return ImportResult(sf.filename, "failed", sf.message, None, sf.id)
    if ai.reconciles or rule_result is None:
        return _store_parsed(db, sf, ai)
    # Neither adds up: keep the rules version (deterministic) for review.
    return _store_parsed(db, sf, rule_result)


def reparse_all(db: Session, user_id: int) -> dict:
    """Delete the user's receipts and parse every uploaded PDF again.

    Product names, merges and categories survive because they live in
    products/product_aliases, which are matched by receipt name again.
    """
    counts: dict[str, int] = {}
    for r in db.scalars(select(Receipt).where(Receipt.user_id == user_id)):
        db.delete(r)
    db.flush()
    for sf in db.scalars(select(SourceFile).where(SourceFile.user_id == user_id)
                         .order_by(SourceFile.id)):
        if sf.text is None:
            try:
                sf.text = pdf_to_text(sf.data)
            except ExtractError as e:
                _finish(sf, "failed", str(e))
                counts["failed"] = counts.get("failed", 0) + 1
                continue
        res = process(db, sf)
        counts[res.status] = counts.get(res.status, 0) + 1
    product_svc.delete_orphans(db, user_id)
    return counts
