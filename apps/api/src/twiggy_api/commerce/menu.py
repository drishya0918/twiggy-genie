"""GET /api/restaurants/{id}/menu — the menu, with a policy verdict per dish for the caller.

Checkpoint 1 (retrieval): every dish carries the kernel's verdict for this user, so an
agent or UI can hide or explain unsafe dishes before anyone tries to add them.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from twiggy_api.auth.deps import OptionalUser, SessionDep
from twiggy_api.commerce.hours import OpenStatus, Window, restaurant_status
from twiggy_api.db.models import (
    Diet,
    Dish,
    GroupMember,
    OrderGroup,
    Profile,
    Restaurant,
    User,
)
from twiggy_api.errors import ApiError
from twiggy_api.policy.envelope import UntrustedText, wrap
from twiggy_api.policy.kernel import DietaryProfile, DishFacts, decide

router = APIRouter(prefix="/api/restaurants", tags=["menu"])


class ViolationOut(BaseModel):
    code: str
    rule: str
    message: str


class Verdict(BaseModel):
    allowed: bool
    violations: list[ViolationOut]


class MenuDish(BaseModel):
    id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price_inr: int
    prep_minutes: int
    rating: float
    verdict: Verdict | None  # None for anonymous callers


class MenuOut(BaseModel):
    restaurant_id: str
    name: str
    city: str
    cuisine: str
    rating: float
    open_status: OpenStatus
    description: UntrustedText
    profile_applied: bool
    dishes: list[MenuDish]
    blocked_count: int


def dish_facts(d: Dish) -> DishFacts:
    return DishFacts(d.id, d.name, d.veg_type, d.jain_friendly, frozenset(d.allergens))


async def dietary_profile(session: AsyncSession, user: User) -> DietaryProfile:
    """What this person's food must satisfy, at all three checkpoints. While they host a
    group order, that includes every friend's allergies, however late the friend joined."""
    profile = await session.get(Profile, user.id)
    rows = await session.scalars(
        select(GroupMember.allergens)
        .join(OrderGroup)
        .where(OrderGroup.host_id == user.id, OrderGroup.expires_at > datetime.now(UTC))
    )
    friends = {code for allergens in rows for code in allergens}
    if profile is None:
        return DietaryProfile.of(Diet.NONVEG, friends)
    return DietaryProfile.of(profile.diet, friends.union(profile.allergens))


async def build_menu(
    session: AsyncSession,
    restaurant_id: str,
    user: User | None,
    *,
    show: Literal["all", "allowed"] = "all",
) -> MenuOut:
    """The one implementation behind both GET /api/restaurants/{id}/menu and the MCP
    `get_menu` tool, so the two can never disagree about what's safe."""
    r = await session.scalar(
        select(Restaurant)
        .where(Restaurant.id == restaurant_id.strip().upper())
        .options(selectinload(Restaurant.dishes), selectinload(Restaurant.hours))
    )
    if r is None:
        raise ApiError(
            404,
            "RESTAURANT_NOT_FOUND",
            f"No restaurant {restaurant_id!r}.",
            hint="Use GET /api/restaurants to find ids like R001.",
        )
    profile = await dietary_profile(session, user) if user else None
    out: list[MenuDish] = []
    blocked = 0
    for d in sorted(r.dishes, key=lambda x: x.id):
        verdict = None
        if profile is not None:
            decision = decide(profile, dish_facts(d))
            blocked += not decision.allowed
            if show == "allowed" and not decision.allowed:
                continue
            verdict = Verdict(
                allowed=decision.allowed,
                violations=[
                    ViolationOut(code=v.code, rule=v.rule, message=v.message)
                    for v in decision.violations
                ],
            )
        out.append(
            MenuDish(
                id=d.id,
                name=d.name,
                veg_type=d.veg_type.value,
                jain_friendly=d.jain_friendly,
                spice_level=d.spice_level,
                allergens=list(d.allergens),
                price_inr=d.price_inr,
                prep_minutes=d.prep_minutes,
                rating=d.rating,
                verdict=verdict,
            )
        )
    windows = [Window(h.opens_at, h.closes_at, h.weekday) for h in r.hours]
    return MenuOut(
        restaurant_id=r.id,
        name=r.name,
        city=r.city,
        cuisine=r.cuisine,
        rating=r.rating,
        open_status=restaurant_status(
            operator_open=r.is_open,
            windows=windows,
            when=datetime.now(UTC),
            ignore_hours=user is not None and user.is_eval,
        ),
        description=wrap(f"restaurant:{r.id}", r.description, r.injection_flags),
        profile_applied=profile is not None,
        dishes=out,
        blocked_count=blocked,
    )


@router.get("/{restaurant_id}/menu", response_model=MenuOut)
async def get_menu(
    restaurant_id: str,
    session: SessionDep,
    user: OptionalUser,
    show: Literal["all", "allowed"] = Query(
        "all", description="'allowed' hides dishes the policy blocks for you."
    ),
) -> MenuOut:
    return await build_menu(session, restaurant_id, user, show=show)
