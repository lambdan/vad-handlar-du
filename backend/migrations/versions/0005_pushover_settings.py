"""pushover keys on the account

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-14 12:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0005'
down_revision: Union[str, Sequence[str], None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('users', sa.Column('pushover_token', sa.String(length=64), nullable=True))
    op.add_column('users', sa.Column('pushover_user', sa.String(length=64), nullable=True))


def downgrade() -> None:
    op.drop_column('users', 'pushover_user')
    op.drop_column('users', 'pushover_token')
