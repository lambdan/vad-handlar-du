from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Category, Product, ProductAlias, Receipt, ReceiptLine, Store, User
from ..services import products as svc
from ..services import stats
from ..services.categories import EXAMPLES
from .deps import current_user

router = APIRouter(prefix="/api", tags=["products"])


def _own(db: Session, user: User, product_id: int) -> Product:
    p = db.get(Product, product_id)
    if not p or p.user_id != user.id:
        raise HTTPException(404, "Produkten finns inte")
    return p


@router.get("/categories")
def categories(user: User = Depends(current_user), db: Session = Depends(get_db)):
    top: dict[int, list[str]] = {}
    for cat_id, name in db.execute(text("""
        SELECT category_id, name FROM (
            SELECT p.category_id, p.name,
                   row_number() OVER (PARTITION BY p.category_id ORDER BY count(l.id) DESC, p.name) AS rank
            FROM products p JOIN receipt_lines l ON l.product_id = p.id
            WHERE p.user_id = :uid AND p.category_id IS NOT NULL
            GROUP BY p.id) ranked
        WHERE rank <= 3 ORDER BY category_id, rank"""), {"uid": user.id}):
        top.setdefault(cat_id, []).append(name)
    return [{"id": c.id, "slug": c.slug, "name": c.name,
             "examples": EXAMPLES.get(c.slug, ""), "top": top.get(c.id, [])}
            for c in db.scalars(select(Category).order_by(Category.sort))]


@router.get("/products")
def list_products(q: str | None = None, category: str | None = None, sort: str = "times",
                  limit: int = 100, offset: int = 0,
                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    filters = ["p.user_id = :uid"]
    params: dict = {"uid": user.id, "lim": min(limit, 500), "off": max(offset, 0)}
    if q:
        filters.append("(p.name ILIKE :q OR EXISTS (SELECT 1 FROM product_aliases a "
                       "WHERE a.product_id = p.id AND a.raw_name ILIKE :q))")
        params["q"] = f"%{q.strip()}%"
    if category == "none":
        filters.append("p.category_id IS NULL")
    elif category:
        filters.append("c.slug = :cat")
        params["cat"] = category
    order = {"times": "times DESC, spent DESC", "spent": "spent DESC", "name": "p.name ASC",
             "last": "last_bought DESC"}.get(sort, "times DESC")
    where = " AND ".join(filters)
    rows = [dict(r._mapping) for r in db.execute(text(f"""
        SELECT p.id, p.name, c.name AS category, c.slug AS category_slug, p.category_source,
               count(l.id) AS times, coalesce(sum(l.net_ore), 0)::bigint AS spent,
               (array_agg(l.unit_price_ore ORDER BY r.purchased_at DESC))[1] AS last_price,
               (array_agg(l.unit ORDER BY r.purchased_at DESC))[1] AS unit,
               max(r.purchased_at) AS last_bought,
               count(*) OVER () AS total_count
        FROM products p LEFT JOIN categories c ON c.id = p.category_id
        LEFT JOIN receipt_lines l ON l.product_id = p.id
        LEFT JOIN receipts r ON r.id = l.receipt_id
        WHERE {where}
        GROUP BY p.id, c.name, c.slug ORDER BY {order} LIMIT :lim OFFSET :off"""), params)]
    total = rows[0]["total_count"] if rows else 0
    for r in rows:
        r.pop("total_count")
        r["last_bought"] = r["last_bought"].isoformat() if r["last_bought"] else None
    return {"total": total, "items": rows}


@router.get("/products/{product_id}")
def get_product(product_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = _own(db, user, product_id)
    history = db.execute(
        select(ReceiptLine.id, Receipt.id, Receipt.purchased_at, Store.name, Store.chain,
               ReceiptLine.qty, ReceiptLine.unit, ReceiptLine.unit_price_ore, ReceiptLine.amount_ore,
               ReceiptLine.net_ore, ReceiptLine.raw_name)
        .join(Receipt, Receipt.id == ReceiptLine.receipt_id).join(Store, Store.id == Receipt.store_id)
        .where(ReceiptLine.product_id == p.id).order_by(Receipt.purchased_at)
    ).all()
    purchases = [{
        "line_id": lid, "receipt_id": rid, "purchased_at": at.isoformat(), "store": store,
        "chain": chain, "qty": float(qty), "unit": unit, "unit_price_ore": up, "amount_ore": amt,
        "net_ore": net, "raw_name": raw,
    } for lid, rid, at, store, chain, qty, unit, up, amt, net, raw in history]
    alias_counts = dict(db.execute(
        select(ReceiptLine.raw_name, func.count()).where(ReceiptLine.product_id == p.id)
        .group_by(ReceiptLine.raw_name)).all())
    alias_chains = dict(db.execute(
        select(ReceiptLine.raw_name, func.min(Store.chain))
        .join(Receipt, Receipt.id == ReceiptLine.receipt_id).join(Store, Store.id == Receipt.store_id)
        .where(ReceiptLine.product_id == p.id).group_by(ReceiptLine.raw_name)).all())
    aliases = [{"id": a.id, "raw_name": a.raw_name, "count": alias_counts.get(a.raw_name, 0),
                "chain": alias_chains.get(a.raw_name)}
               for a in db.scalars(select(ProductAlias).where(ProductAlias.product_id == p.id))]
    aliases.sort(key=lambda a: -a["count"])
    # Average unit price per chain over the last 12 months of purchases.
    chain_avg = [dict(r._mapping) for r in db.execute(text("""
        SELECT s.chain, round(avg(l.unit_price_ore))::bigint AS avg_price, count(*) AS n
        FROM receipt_lines l JOIN receipts r ON r.id = l.receipt_id JOIN stores s ON s.id = r.store_id
        WHERE l.product_id = :pid AND l.amount_ore > 0
          AND r.purchased_at > (SELECT max(r2.purchased_at) FROM receipt_lines l2
                                JOIN receipts r2 ON r2.id = l2.receipt_id WHERE l2.product_id = :pid)
                               - interval '12 months'
        GROUP BY s.chain ORDER BY avg_price"""), {"pid": p.id})]
    years = stats.years(db, user.id)
    this_year = years[0] if years else None
    return {
        "id": p.id, "name": p.name,
        "category": p.category.slug if p.category else None,
        "category_name": p.category.name if p.category else None,
        "category_source": p.category_source,
        "aliases": aliases,
        "purchases": purchases,
        "chain_prices": chain_avg,
        "spent_ore": sum(x["net_ore"] for x in purchases),
        "spent_this_year_ore": sum(x["net_ore"] for x in purchases
                                   if this_year and x["purchased_at"][:4] == str(this_year)),
        "this_year": this_year,
        "suggestions": svc.suggestions(db, user.id, p.id),
    }


class ProductPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=255)
    category: str | None = None  # slug; "" clears


@router.patch("/products/{product_id}")
def patch_product(product_id: int, body: ProductPatch, user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    p = _own(db, user, product_id)
    if body.name is not None:
        p.name = body.name.strip()
    if body.category is not None:
        if body.category == "":
            p.category_id, p.category_source = None, "user"
        else:
            c = db.scalar(select(Category).where(Category.slug == body.category))
            if not c:
                raise HTTPException(400, "Okänd kategori")
            p.category_id, p.category_source = c.id, "user"
            # Keep deposit flags in step with the category.
            db.execute(text("UPDATE receipt_lines SET is_deposit = :d WHERE product_id = :pid"),
                       {"d": c.slug == "pant", "pid": p.id})
    db.commit()
    return {"ok": True}


class BulkCategory(BaseModel):
    product_ids: list[int]
    category: str


@router.post("/products/bulk-category")
def bulk_category(body: BulkCategory, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = db.scalar(select(Category).where(Category.slug == body.category))
    if not c:
        raise HTTPException(400, "Okänd kategori")
    for pid in body.product_ids:
        p = _own(db, user, pid)
        p.category_id, p.category_source = c.id, "user"
    db.commit()
    return {"ok": True}


class MergeBody(BaseModel):
    source_ids: list[int]


@router.post("/products/{product_id}/merge")
def merge(product_id: int, body: MergeBody, user: User = Depends(current_user),
          db: Session = Depends(get_db)):
    _own(db, user, product_id)
    try:
        for sid in body.source_ids:
            svc.merge(db, user.id, product_id, sid)
    except LookupError as e:
        raise HTTPException(404, "Produkten finns inte") from e
    db.commit()
    return {"ok": True}


class DismissBody(BaseModel):
    other_id: int


@router.post("/products/{product_id}/not-same")
def not_same(product_id: int, body: DismissBody, user: User = Depends(current_user),
             db: Session = Depends(get_db)):
    _own(db, user, product_id)
    _own(db, user, body.other_id)
    svc.dismiss(db, user.id, product_id, body.other_id)
    db.commit()
    return {"ok": True}


@router.post("/products/aliases/{alias_id}/split")
def split(alias_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    try:
        new = svc.split_alias(db, user.id, alias_id)
    except LookupError as e:
        raise HTTPException(404, "Namnet finns inte") from e
    db.commit()
    return {"id": new.id}


@router.get("/stats/years")
def stat_years(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return stats.years(db, user.id)


@router.get("/stats/overview")
def stat_overview(year: int | None = None, user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    return stats.overview(db, user.id, year)


@router.get("/stats/recap/{year}")
def stat_recap(year: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return stats.recap(db, user.id, year)
