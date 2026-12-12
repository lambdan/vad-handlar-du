"""Category suggestions from keyword rules (regexes stored on each category)."""
from __future__ import annotations

import re

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..models import Category, Product, ProductAlias

# Used by stats and the importer, so they can't be deleted.
PROTECTED = {"pant", "kassar", "snacks-godis"}

Rules = list[tuple[int, list[re.Pattern]]]


def split_patterns(patterns: str) -> list[str]:
    return [p.strip() for p in patterns.splitlines() if p.strip()]


def invalid_pattern(patterns: str) -> str | None:
    for p in split_patterns(patterns):
        try:
            re.compile(p)
        except re.error:
            return p
    return None


def load_rules(db: Session) -> Rules:
    cats = db.scalars(select(Category).order_by(Category.rule_order, Category.sort))
    return [(c.id, [re.compile(p, re.IGNORECASE) for p in split_patterns(c.patterns)]) for c in cats
            if c.patterns.strip()]


def rule_category_id(rules: Rules, raw_name: str) -> int | None:
    for cat_id, pats in rules:
        if any(p.search(raw_name) for p in pats):
            return cat_id
    return None


def apply_rules(db: Session) -> int:
    """Re-run the rules on every product not categorized by hand. Returns how many changed."""
    rules = load_rules(db)
    aliases: dict[int, list[str]] = {}
    for pid, raw in db.execute(select(ProductAlias.product_id, ProductAlias.raw_name)):
        aliases.setdefault(pid, []).append(raw)
    changed = []
    for p in db.scalars(select(Product).where(
            (Product.category_source.is_(None)) | (Product.category_source == "rule"))):
        new_id = next((c for raw in aliases.get(p.id, []) if (c := rule_category_id(rules, raw))), None)
        if new_id != p.category_id:
            p.category_id = new_id
            p.category_source = "rule" if new_id else None
            changed.append(p.id)
    db.flush()
    if changed:
        sync_deposit_flags(db, changed)
    return len(changed)


def sync_deposit_flags(db: Session, product_ids: list[int]) -> None:
    db.execute(text("""
        UPDATE receipt_lines l SET is_deposit = coalesce(c.slug = 'pant', false)
        FROM products p LEFT JOIN categories c ON c.id = p.category_id
        WHERE l.product_id = p.id AND p.id = ANY(:ids)"""), {"ids": product_ids})


def categories_by_slug(db: Session) -> dict[str, Category]:
    return {c.slug: c for c in db.scalars(select(Category))}
