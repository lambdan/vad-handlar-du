from __future__ import annotations

import re
import unicodedata

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Category, Product, User
from ..services import categories as svc
from .deps import current_user

router = APIRouter(prefix="/api/categories", tags=["categories"])


def _slugify(name: str) -> str:
    s = unicodedata.normalize("NFKD", name.lower().replace("&", "-"))
    s = re.sub(r"[^a-z0-9]+", "-", s.encode("ascii", "ignore").decode()).strip("-")[:28] or "kategori"
    return s


def _unique_slug(db: Session, name: str) -> str:
    base = slug = _slugify(name)
    n = 2
    while db.scalar(select(Category.id).where(Category.slug == slug)):
        slug, n = f"{base}-{n}", n + 1
    return slug


def _get(db: Session, category_id: int) -> Category:
    c = db.get(Category, category_id)
    if not c:
        raise HTTPException(404, "Kategorin finns inte")
    return c


def _check_patterns(patterns: str | None) -> None:
    if patterns is not None and (bad := svc.invalid_pattern(patterns)):
        raise HTTPException(400, f"Ogiltigt mönster: {bad}")


@router.get("")
def list_categories(user: User = Depends(current_user), db: Session = Depends(get_db)):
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
    counts = dict(db.execute(select(Product.category_id, func.count()).where(
        Product.user_id == user.id).group_by(Product.category_id)).all())
    return [{"id": c.id, "slug": c.slug, "name": c.name, "examples": c.examples,
             "patterns": svc.split_patterns(c.patterns), "rule_order": c.rule_order,
             "products": counts.get(c.id, 0), "protected": c.slug in svc.PROTECTED,
             "top": top.get(c.id, [])}
            for c in db.scalars(select(Category).order_by(Category.sort))]


class CategoryBody(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=64)
    examples: str | None = Field(None, max_length=500)
    patterns: str | None = None  # one regex per line
    rule_order: int | None = None


def _apply(c: Category, body: CategoryBody) -> None:
    if body.name is not None:
        c.name = body.name.strip()
    if body.examples is not None:
        c.examples = body.examples.strip()
    if body.patterns is not None:
        c.patterns = "\n".join(svc.split_patterns(body.patterns))
    if body.rule_order is not None:
        c.rule_order = body.rule_order


@router.post("")
def create_category(body: CategoryBody, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not body.name or not body.name.strip():
        raise HTTPException(400, "Namn saknas")
    _check_patterns(body.patterns)
    last = db.scalar(select(func.max(Category.sort))) or 0
    c = Category(slug=_unique_slug(db, body.name), name="", sort=last + 1, examples="", patterns="")
    _apply(c, body)
    db.add(c)
    db.flush()
    changed = svc.apply_rules(db) if c.patterns else 0
    db.commit()
    return {"id": c.id, "slug": c.slug, "changed": changed}


@router.patch("/{category_id}")
def update_category(category_id: int, body: CategoryBody, user: User = Depends(current_user),
                    db: Session = Depends(get_db)):
    c = _get(db, category_id)
    _check_patterns(body.patterns)
    rules_before = (c.patterns, c.rule_order)
    _apply(c, body)
    changed = svc.apply_rules(db) if (c.patterns, c.rule_order) != rules_before else 0
    db.commit()
    return {"ok": True, "changed": changed}


@router.delete("/{category_id}")
def delete_category(category_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = _get(db, category_id)
    if c.slug in svc.PROTECTED:
        raise HTTPException(400, "Den här kategorin används av statistiken och kan inte tas bort")
    db.delete(c)
    db.flush()
    changed = svc.apply_rules(db)
    db.commit()
    return {"ok": True, "changed": changed}


class OrderBody(BaseModel):
    ids: list[int]


@router.put("/order")
def reorder(body: OrderBody, user: User = Depends(current_user), db: Session = Depends(get_db)):
    for i, cid in enumerate(body.ids):
        _get(db, cid).sort = i + 1
    db.commit()
    return {"ok": True}
