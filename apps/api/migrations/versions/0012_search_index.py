"""index restaurants by lower(city)

Revision ID: 0012
Revises: 0011
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_restaurants_lower_city", "restaurants", [sa.text("lower(city)")], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_restaurants_lower_city", table_name="restaurants")
