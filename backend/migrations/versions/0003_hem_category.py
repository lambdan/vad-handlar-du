"""hem & elektronik category

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-12 12:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

AFTER_SLUG = "hushall"


def upgrade() -> None:
    conn = op.get_bind()
    after_sort = conn.execute(sa.text("SELECT sort FROM categories WHERE slug = :s"),
                              {"s": AFTER_SLUG}).scalar_one()
    conn.execute(sa.text("UPDATE categories SET sort = sort + 1 WHERE sort > :s"), {"s": after_sort})
    conn.execute(sa.text("INSERT INTO categories (slug, name, sort) VALUES ('hem', 'Hem & elektronik', :s)"),
                 {"s": after_sort + 1})


def downgrade() -> None:
    conn = op.get_bind()
    hem_sort = conn.execute(sa.text("SELECT sort FROM categories WHERE slug = 'hem'")).scalar_one()
    conn.execute(sa.text("UPDATE products SET category_id = NULL, category_source = NULL "
                         "WHERE category_id = (SELECT id FROM categories WHERE slug = 'hem')"))
    conn.execute(sa.text("DELETE FROM categories WHERE slug = 'hem'"))
    conn.execute(sa.text("UPDATE categories SET sort = sort - 1 WHERE sort > :s"), {"s": hem_sort})
