"""Product identity: mapping receipt names to products, merging, suggestions."""
from __future__ import annotations

import difflib
import re

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from ..models import Product, ProductAlias, ProductNotSame, ReceiptLine
from .categories import categories_by_slug, rule_category


def normalize_raw(name: str) -> str:
    """Key used to match receipt names: upper case, single spaces, no leading '*'."""
    return re.sub(r"\s+", " ", name.strip().lstrip("*").strip()).upper()


def display_name(raw: str) -> str:
    """'MELLANMJÖ 1,5% LF' -> 'Mellanmjö 1,5% LF'; mixed-case names are kept."""
    raw = re.sub(r"\s+", " ", raw.strip().lstrip("*").strip())
    if raw != raw.upper():
        return raw[:1].upper() + raw[1:]
    words = raw.split(" ")
    out = []
    for i, w in enumerate(words):
        # Keep short all-caps tokens with digits or abbreviations (LF, 2L, 6P) as they are.
        if len(w) <= 2 and i > 0 or any(c.isdigit() for c in w):
            out.append(w)
        else:
            out.append(w.lower() if i else w[:1] + w[1:].lower())
    return " ".join(out)


def product_for_raw(db: Session, user_id: int, raw_name: str, cache: dict | None = None) -> Product:
    key = normalize_raw(raw_name)
    if cache is not None and key in cache:
        return cache[key]
    alias = db.scalar(select(ProductAlias).where(
        ProductAlias.user_id == user_id, ProductAlias.raw_name == key))
    if alias:
        product = alias.product
    else:
        product = Product(user_id=user_id, name=display_name(raw_name))
        slug = rule_category(key)
        if slug:
            cat = categories_by_slug(db).get(slug)
            if cat:
                product.category_id = cat.id
                product.category_source = "rule"
        db.add(product)
        db.flush()
        db.add(ProductAlias(user_id=user_id, raw_name=key, product_id=product.id))
        db.flush()
    if cache is not None:
        cache[key] = product
    return product


def merge(db: Session, user_id: int, target_id: int, source_id: int) -> None:
    """Move everything from source into target and delete source."""
    if target_id == source_id:
        return
    target = db.get(Product, target_id)
    source = db.get(Product, source_id)
    if not target or not source or target.user_id != user_id or source.user_id != user_id:
        raise LookupError("product not found")
    db.execute(update(ProductAlias).where(ProductAlias.product_id == source_id)
               .values(product_id=target_id))
    db.execute(update(ReceiptLine).where(ReceiptLine.product_id == source_id)
               .values(product_id=target_id))
    if target.category_id is None and source.category_id is not None:
        target.category_id = source.category_id
        target.category_source = source.category_source
    db.execute(delete(ProductNotSame).where(
        (ProductNotSame.a_id == source_id) | (ProductNotSame.b_id == source_id)))
    db.delete(source)
    db.flush()


def split_alias(db: Session, user_id: int, alias_id: int) -> Product:
    """Turn one receipt name of a product into its own product."""
    alias = db.get(ProductAlias, alias_id)
    if not alias or alias.user_id != user_id:
        raise LookupError("alias not found")
    old = alias.product
    if len(old.aliases) <= 1:
        return old
    new = Product(user_id=user_id, name=display_name(alias.raw_name),
                  category_id=old.category_id, category_source=old.category_source)
    db.add(new)
    db.flush()
    alias.product_id = new.id
    line_ids = select(ReceiptLine.id).where(
        ReceiptLine.product_id == old.id, ReceiptLine.raw_name == alias.raw_name)
    db.execute(update(ReceiptLine).where(ReceiptLine.id.in_(line_ids)).values(product_id=new.id))
    db.flush()
    return new


def _key(name: str) -> str:
    s = name.upper()
    s = re.sub(r"[^A-ZÅÄÖÉ0-9%,]", "", s)
    return s


def suggestions(db: Session, user_id: int, product_id: int, limit: int = 5) -> list[dict]:
    """Products that are probably the same thing, by name similarity of any alias."""
    product = db.get(Product, product_id)
    if not product or product.user_id != user_id:
        return []
    mine = [_key(a.raw_name) for a in product.aliases] + [_key(product.name)]
    dismissed = {
        b for (b,) in db.execute(select(ProductNotSame.b_id).where(
            ProductNotSame.user_id == user_id, ProductNotSame.a_id == product_id))
    } | {
        a for (a,) in db.execute(select(ProductNotSame.a_id).where(
            ProductNotSame.user_id == user_id, ProductNotSame.b_id == product_id))
    }
    rows = db.execute(
        select(ProductAlias.product_id, ProductAlias.raw_name)
        .where(ProductAlias.user_id == user_id, ProductAlias.product_id != product_id)
    ).all()
    best: dict[int, tuple[float, str]] = {}
    for pid, raw in rows:
        if pid in dismissed:
            continue
        k = _key(raw)
        score = max(difflib.SequenceMatcher(None, m, k).ratio() for m in mine)
        # Prefix matches catch truncated receipt names ("BREGOTT NS" vs "BREGOTT NS LF").
        if any(k.startswith(m) or m.startswith(k) for m in mine if min(len(m), len(k)) >= 6):
            score = max(score, 0.9)
        if score >= 0.78 and score > best.get(pid, (0, ""))[0]:
            best[pid] = (score, raw)
    out = []
    for pid, (score, raw) in sorted(best.items(), key=lambda x: -x[1][0])[:limit]:
        p = db.get(Product, pid)
        if p is None:
            continue
        count = db.scalar(select(func.count(ReceiptLine.id)).where(ReceiptLine.product_id == pid))
        out.append({"id": pid, "name": p.name, "raw_name": raw, "score": round(score, 2),
                    "count": count or 0})
    return out


def dismiss(db: Session, user_id: int, a_id: int, b_id: int) -> None:
    lo, hi = sorted((a_id, b_id))
    if not db.get(ProductNotSame, (user_id, lo, hi)):
        db.add(ProductNotSame(user_id=user_id, a_id=lo, b_id=hi))


def delete_orphans(db: Session, user_id: int) -> None:
    """Remove products no receipt line points to any more."""
    used = select(ReceiptLine.product_id).distinct()
    db.execute(delete(Product).where(Product.user_id == user_id, Product.id.not_in(used)))

