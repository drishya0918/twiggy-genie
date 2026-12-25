"""who gets which dish in a group order, and each order's split

Revision ID: 0013
Revises: 0012
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("order_groups", sa.Column("host_dish_id", sa.String(length=8), nullable=True))
    op.add_column("group_members", sa.Column("dish_id", sa.String(length=8), nullable=True))
    op.add_column("orders", sa.Column("shares", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("orders", "shares")
    op.drop_column("group_members", "dish_id")
    op.drop_column("order_groups", "host_dish_id")
