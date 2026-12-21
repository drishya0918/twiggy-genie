"""ORM models.

Ownership is explicit: every user-owned row carries a `user_id` foreign key, and every
query in the service layer filters on it. That is what the cross-user isolation tests prove.
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from twiggy_api.db.base import Base

__all__ = ["Address", "Base", "Diet", "Profile", "User"]


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Diet(enum.StrEnum):
    """Diets form a lattice: jain ⊂ veg ⊂ egg ⊂ nonveg (what each one *allows*)."""

    JAIN = "jain"
    VEG = "veg"
    EGG = "egg"
    NONVEG = "nonveg"


# ---------------------------------------------------------------- users & profiles


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = _uuid_pk()
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(80))
    is_eval: Mapped[bool] = mapped_column(default=False, nullable=False)
    created_at: Mapped[datetime] = _created_at()

    profile: Mapped[Profile] = relationship(back_populates="user", uselist=False)
    addresses: Mapped[list[Address]] = relationship(back_populates="user")


class Profile(Base):
    __tablename__ = "profiles"
    __table_args__ = (
        CheckConstraint("budget_inr IS NULL OR budget_inr > 0", name="budget_positive"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    diet: Mapped[Diet] = mapped_column(
        Enum(Diet, name="diet", values_callable=lambda e: [m.value for m in e]),
        default=Diet.NONVEG,
        nullable=False,
    )
    # Canonical allergen codes after ontology normalization (e.g. "peanut", "tree_nut").
    allergens: Mapped[list[str]] = mapped_column(
        ARRAY(String(32)), default=list, server_default="{}", nullable=False
    )
    budget_inr: Mapped[int | None] = mapped_column(Integer)
    city: Mapped[str | None] = mapped_column(String(64))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    user: Mapped[User] = relationship(back_populates="profile")


class Address(Base):
    __tablename__ = "addresses"
    __table_args__ = (
        CheckConstraint("lat BETWEEN -90 AND 90", name="lat_range"),
        CheckConstraint("lng BETWEEN -180 AND 180", name="lng_range"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    label: Mapped[str] = mapped_column(String(40), default="Home", nullable=False)
    line: Mapped[str] = mapped_column(Text, nullable=False)
    city: Mapped[str] = mapped_column(String(64), nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    is_default: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = _created_at()

    user: Mapped[User] = relationship(back_populates="addresses")
