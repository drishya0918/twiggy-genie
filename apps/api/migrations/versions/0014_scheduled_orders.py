"""scheduled orders

Revision ID: 0014
Revises: 0013
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Nothing in this migration may use the new value: Postgres allows that only after commit.
    op.execute("ALTER TYPE order_status ADD VALUE IF NOT EXISTS 'SCHEDULED' BEFORE 'PLACED'")
    op.add_column("orders", sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "orders", sa.Column("avoiding", postgresql.ARRAY(sa.String(length=32)), nullable=True)
    )
    op.create_index("ix_orders_scheduled_for", "orders", ["scheduled_for"], unique=False)


def downgrade() -> None:
    # Postgres can't drop an enum value. An unused one does no harm.
    op.execute("UPDATE orders SET status = 'CANCELLED' WHERE status::text = 'SCHEDULED'")
    op.drop_index("ix_orders_scheduled_for", table_name="orders")
    op.drop_column("orders", "avoiding")
    op.drop_column("orders", "scheduled_for")
