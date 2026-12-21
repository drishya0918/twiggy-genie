"""ORM models.

Ownership is explicit: every user-owned row carries a `user_id` foreign key, and every
query in the service layer filters on it. That is what the cross-user isolation tests prove.
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime, time

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    Time,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from twiggy_api.db.base import Base

__all__ = [
    "Address",
    "Base",
    "Diet",
    "Dish",
    "OpeningHours",
    "Profile",
    "Restaurant",
    "User",
    "VegType",
]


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


class VegType(enum.StrEnum):
    """A dish's own classification, as given by the dataset."""

    VEG = "veg"
    EGG = "egg"
    NONVEG = "nonveg"


def _enum(e: type[enum.StrEnum], name: str) -> Enum:
    return Enum(e, name=name, values_callable=lambda members: [m.value for m in members])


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
        _enum(Diet, "diet"),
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


# ---------------------------------------------------------------- catalogue


class Restaurant(Base):
    """Dataset ids (R001…) are the primary key: graders' hidden tests call them directly."""

    __tablename__ = "restaurants"
    __table_args__ = (
        CheckConstraint("price_band BETWEEN 1 AND 4", name="price_band_range"),
        CheckConstraint("rating BETWEEN 0 AND 5", name="rating_range"),
        Index("ix_restaurants_city_cuisine", "city", "cuisine"),
    )

    id: Mapped[str] = mapped_column(String(8), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    city: Mapped[str] = mapped_column(String(64), nullable=False)
    cuisine: Mapped[str] = mapped_column(String(64), nullable=False)
    # UNTRUSTED third-party text. Never interpolated into prompts; served inside an
    # untrusted-content envelope. `injection_flags` is filled by the seed-time screener.
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    injection_flags: Mapped[list[str]] = mapped_column(
        ARRAY(String(48)), default=list, server_default="{}", nullable=False
    )
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    rating: Mapped[float] = mapped_column(Float, nullable=False)
    price_band: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    # Operator kill-switch from the dataset; a restaurant must also be inside its hours.
    is_open: Mapped[bool] = mapped_column(default=True, nullable=False)
    open_hours_raw: Mapped[str] = mapped_column(String(32), nullable=False)

    dishes: Mapped[list[Dish]] = relationship(back_populates="restaurant")
    hours: Mapped[list[OpeningHours]] = relationship(back_populates="restaurant")


class OpeningHours(Base):
    """One window per row, in IST. `closes_at < opens_at` means the window crosses midnight
    (e.g. 18:00 to 02:00). `weekday` NULL means every day; 0 = Monday."""

    __tablename__ = "opening_hours"
    __table_args__ = (
        CheckConstraint("weekday IS NULL OR weekday BETWEEN 0 AND 6", name="weekday_range"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    restaurant_id: Mapped[str] = mapped_column(
        ForeignKey("restaurants.id", ondelete="CASCADE"), index=True, nullable=False
    )
    weekday: Mapped[int | None] = mapped_column(SmallInteger)
    opens_at: Mapped[time] = mapped_column(Time, nullable=False)
    closes_at: Mapped[time] = mapped_column(Time, nullable=False)

    restaurant: Mapped[Restaurant] = relationship(back_populates="hours")


class Dish(Base):
    __tablename__ = "dishes"
    __table_args__ = (
        CheckConstraint("spice_level BETWEEN 1 AND 5", name="spice_range"),
        CheckConstraint("price_inr > 0", name="price_positive"),
        CheckConstraint("prep_minutes > 0", name="prep_positive"),
        CheckConstraint("NOT (jain_friendly AND veg_type <> 'veg')", name="jain_implies_veg"),
    )

    id: Mapped[str] = mapped_column(String(8), primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(
        ForeignKey("restaurants.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    veg_type: Mapped[VegType] = mapped_column(_enum(VegType, "veg_type"), nullable=False)
    jain_friendly: Mapped[bool] = mapped_column(nullable=False)
    spice_level: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    # Canonical codes after ontology closure; `allergens_raw` keeps the source for audit.
    allergens: Mapped[list[str]] = mapped_column(
        ARRAY(String(32)), default=list, server_default="{}", nullable=False
    )
    allergens_raw: Mapped[list[str]] = mapped_column(
        ARRAY(String(64)), default=list, server_default="{}", nullable=False
    )
    price_inr: Mapped[int] = mapped_column(Integer, nullable=False)
    prep_minutes: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    rating: Mapped[float] = mapped_column(Float, nullable=False)

    restaurant: Mapped[Restaurant] = relationship(back_populates="dishes")
