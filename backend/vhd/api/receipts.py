from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..config import settings
from ..db import get_db
from ..models import Receipt, ReceiptLine, SourceFile, Store, User
from ..parsing import FORMAT_LABELS
from ..services import importer, watcher
from ..services import products as product_svc
from .deps import current_user

router = APIRouter(prefix="/api", tags=["receipts"])
MAX_UPLOAD = 10 * 1024 * 1024


def _receipt_row(r: Receipt, items: int, saved: int) -> dict:
    return {
        "id": r.id, "purchased_at": r.purchased_at.isoformat(), "store": r.store.name,
        "chain": r.store.chain, "total_ore": r.total_ore, "items": items, "saved_ore": saved,
        "status": r.status, "format": r.format,
    }


@router.get("/receipts")
def list_receipts(year: int | None = None, store_id: int | None = None, status: str | None = None,
                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = (select(Receipt).where(Receipt.user_id == user.id)
         .options(selectinload(Receipt.store), selectinload(Receipt.lines)
                  .selectinload(ReceiptLine.discounts), selectinload(Receipt.adjustments))
         .order_by(Receipt.purchased_at.desc()))
    if year:
        q = q.where(func.extract("year", func.timezone("Europe/Stockholm", Receipt.purchased_at)) == year)
    if store_id:
        q = q.where(Receipt.store_id == store_id)
    if status:
        q = q.where(Receipt.status == status)
    out = []
    for r in db.scalars(q):
        saved = -sum(d.amount_ore for l in r.lines for d in l.discounts
                     if not d.informational and d.amount_ore < 0)
        saved -= sum(a.amount_ore for a in r.adjustments if a.amount_ore < 0)
        out.append(_receipt_row(r, len(r.lines), saved))
    return out


@router.get("/stores")
def list_stores(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Store.id, Store.name, Store.chain, func.count(Receipt.id))
        .join(Receipt, Receipt.store_id == Store.id).where(Receipt.user_id == user.id)
        .group_by(Store.id).order_by(func.count(Receipt.id).desc())
    ).all()
    return [{"id": i, "name": n, "chain": c, "visits": v} for i, n, c, v in rows]


def _get_receipt(db: Session, user: User, receipt_id: int) -> Receipt:
    r = db.get(Receipt, receipt_id)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "Kvittot finns inte")
    return r


def receipt_detail(r: Receipt) -> dict:
    return {
        "id": r.id, "purchased_at": r.purchased_at.isoformat(), "store": r.store.name,
        "store_id": r.store_id, "chain": r.store.chain, "external_id": r.external_id,
        "total_ore": r.total_ore, "computed_ore": r.computed_ore, "status": r.status,
        "format": r.format, "format_label": FORMAT_LABELS.get(r.format, r.format),
        "has_pdf": r.source_file_id is not None,
        "lines": [{
            "id": l.id, "raw_name": l.raw_name, "product_id": l.product_id, "product": l.product.name,
            "category": l.product.category.name if l.product.category else None,
            "qty": float(l.qty), "unit": l.unit, "unit_price_ore": l.unit_price_ore,
            "amount_ore": l.amount_ore, "net_ore": l.net_ore, "is_deposit": l.is_deposit,
            "discounts": [{"label": d.label, "amount_ore": d.amount_ore,
                           "informational": d.informational} for d in l.discounts],
        } for l in r.lines],
        "adjustments": [{"label": a.label, "amount_ore": a.amount_ore} for a in r.adjustments],
    }


@router.get("/receipts/{receipt_id}")
def get_receipt(receipt_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return receipt_detail(_get_receipt(db, user, receipt_id))


@router.get("/receipts/{receipt_id}/pdf")
def get_pdf(receipt_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = _get_receipt(db, user, receipt_id)
    sf = db.get(SourceFile, r.source_file_id) if r.source_file_id else None
    if not sf:
        raise HTTPException(404, "PDF saknas")
    return Response(sf.data, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="kvitto-{r.id}.pdf"'})


@router.delete("/receipts/{receipt_id}")
def delete_receipt(receipt_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = _get_receipt(db, user, receipt_id)
    sf_id = r.source_file_id
    db.delete(r)
    if sf_id:  # also forget the file so it can be uploaded again
        sf = db.get(SourceFile, sf_id)
        if sf:
            db.delete(sf)
    db.flush()
    product_svc.delete_orphans(db, user.id)
    db.commit()
    return {"ok": True}


class EditLine(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    amount: Decimal
    qty: Decimal = Decimal(1)
    unit: str = "st"
    discount: Decimal = Decimal(0)


class EditLines(BaseModel):
    lines: list[EditLine]
    accept: bool = False  # save as OK even if it doesn't add up


@router.put("/receipts/{receipt_id}/lines")
def edit_lines(receipt_id: int, body: EditLines, user: User = Depends(current_user),
               db: Session = Depends(get_db)):
    """Replace the lines of a receipt (used to fix receipts in review)."""
    from ..parsing.model import Adjustment, Discount, Line, ParsedReceipt

    r = _get_receipt(db, user, receipt_id)
    parsed = ParsedReceipt(
        format=r.format, chain=r.store.chain, store=r.store.name, external_id=r.external_id,
        purchased_at=r.purchased_at, total=Decimal(r.total_ore) / 100,
        adjustments=[Adjustment(a.label, Decimal(a.amount_ore) / 100) for a in r.adjustments],
    )
    for el in body.lines:
        qty = el.qty if el.qty > 0 else Decimal(1)
        line = Line(el.name.strip(), el.amount, qty, "kg" if el.unit == "kg" else "st", el.amount / qty)
        if el.discount:
            line.discounts.append(Discount("Rabatt", -abs(el.discount)))
        parsed.lines.append(line)
    sf_id = r.source_file_id
    db.delete(r)
    db.flush()
    new = importer.save_receipt(db, user.id, parsed, sf_id)
    if body.accept:
        new.status = "ok"
    product_svc.delete_orphans(db, user.id)
    db.commit()
    db.refresh(new)
    return receipt_detail(new)


@router.post("/import")
async def upload(files: list[UploadFile] = File(...), user: User = Depends(current_user),
                 db: Session = Depends(get_db)):
    results = []
    for f in files:
        data = await f.read(MAX_UPLOAD + 1)
        name = f.filename or "kvitto.pdf"
        if len(data) > MAX_UPLOAD:
            results.append(importer.ImportResult(name, "failed", "Filen är för stor (max 10 MB)"))
            continue
        res = importer.import_file(db, user, name, data)
        db.commit()
        results.append(res)
    return [r.__dict__ for r in results]


@router.get("/import/files")
def list_source_files(user: User = Depends(current_user), db: Session = Depends(get_db),
                      limit: int = 100):
    rows = db.execute(
        select(SourceFile.id, SourceFile.filename, SourceFile.status, SourceFile.message,
               SourceFile.uploaded_at, Receipt.id, Receipt.status, Receipt.total_ore,
               Receipt.purchased_at, Receipt.format, Store.name,
               select(func.count(ReceiptLine.id)).where(ReceiptLine.receipt_id == Receipt.id)
               .scalar_subquery())
        .outerjoin(Receipt, Receipt.source_file_id == SourceFile.id)
        .outerjoin(Store, Store.id == Receipt.store_id)
        .where(SourceFile.user_id == user.id)
        .order_by(SourceFile.uploaded_at.desc(), SourceFile.id.desc()).limit(min(limit, 500))
    ).all()
    counts = dict(db.execute(
        select(SourceFile.status, func.count()).where(SourceFile.user_id == user.id)
        .group_by(SourceFile.status)).all())
    review = db.scalar(select(func.count(Receipt.id)).where(
        Receipt.user_id == user.id, Receipt.status == "review")) or 0
    return {
        "watch": _watch_info(),
        "counts": {**counts, "review": review},
        "files": [{
            "id": sid, "filename": fn, "status": st, "message": msg, "uploaded_at": up.isoformat(),
            "receipt_id": rid, "receipt_status": rst, "total_ore": tot,
            "purchased_at": pa.isoformat() if pa else None,
            "format_label": FORMAT_LABELS.get(fmt, fmt) if fmt else None, "store": store,
            "lines": n if rid else None,
        } for sid, fn, st, msg, up, rid, rst, tot, pa, fmt, store, n in rows],
    }


def _watch_info() -> dict | None:
    if not settings.watch_dir:
        return None
    return {"dir": settings.watch_dir, "interval": settings.watch_interval,
            "exists": Path(settings.watch_dir).is_dir()}


@router.post("/import/scan")
def scan_folder(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Scan the watched folder now instead of waiting for the next poll."""
    info = _watch_info()
    if not info or not info["exists"]:
        raise HTTPException(400, "Ingen bevakad mapp")
    res = watcher.scan(db, Path(settings.watch_dir), user)
    return {"counts": res.imported}


@router.post("/import/files/{file_id}/retry")
def retry_file(file_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    sf = db.get(SourceFile, file_id)
    if not sf or sf.user_id != user.id:
        raise HTTPException(404, "Filen finns inte")
    if db.scalar(select(Receipt.id).where(Receipt.source_file_id == sf.id)):
        raise HTTPException(400, "Filen har redan ett kvitto")
    res = importer.process(db, sf)
    db.commit()
    return res.__dict__


@router.delete("/import/files/{file_id}")
def delete_file(file_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    sf = db.get(SourceFile, file_id)
    if not sf or sf.user_id != user.id:
        raise HTTPException(404, "Filen finns inte")
    r = db.scalar(select(Receipt).where(Receipt.source_file_id == sf.id))
    if r:
        db.delete(r)
    db.delete(sf)
    db.flush()
    product_svc.delete_orphans(db, user.id)
    db.commit()
    return {"ok": True}


@router.post("/import/reparse")
def reparse(user: User = Depends(current_user), db: Session = Depends(get_db)):
    counts = importer.reparse_all(db, user.id)
    db.commit()
    return {"counts": counts, "at": datetime.now(UTC).isoformat()}
