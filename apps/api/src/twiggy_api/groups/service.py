"""Group orders. A group lives only until its order is placed, the host closes it, or three
hours pass; then the friends' names and allergies are deleted."""

from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from twiggy_api.cart import service as carts
from twiggy_api.commerce.menu import dish_facts
from twiggy_api.db.models import Diet, GroupMember, OrderGroup, Profile, Restaurant, User
from twiggy_api.errors import ApiError
from twiggy_api.groups.planner import Member, Option, Place, Plan, plan

LIFETIME = timedelta(hours=3)
MAX_FRIENDS = 9  # ten people with the host, well inside the cart's 50-item limit
YOU = "You"


def _missing() -> ApiError:
    return ApiError(
        404, "GROUP_NOT_FOUND", "This group order has ended.", hint="Ask for a new link."
    )


async def mine(session: AsyncSession, host_id: uuid.UUID) -> OrderGroup | None:
    group: OrderGroup | None = await session.scalar(
        select(OrderGroup)
        .where(OrderGroup.host_id == host_id, OrderGroup.expires_at > datetime.now(UTC))
        .options(selectinload(OrderGroup.members))
        .execution_options(populate_existing=True)
    )
    return group


async def start(session: AsyncSession, host: User) -> OrderGroup:
    if group := await mine(session, host.id):
        return group
    await close(session, host.id)  # an expired one may still be there
    # 80 random bits: the link is the only key, so it must not be guessable.
    group = OrderGroup(
        code=secrets.token_urlsafe(10), host_id=host.id, expires_at=datetime.now(UTC) + LIFETIME
    )
    try:
        async with session.begin_nested():
            session.add(group)
    except IntegrityError:  # opened in another tab at the same moment
        pass
    found = await mine(session, host.id)
    assert found is not None
    return found


async def close(session: AsyncSession, host_id: uuid.UUID) -> None:
    await session.execute(delete(OrderGroup).where(OrderGroup.host_id == host_id))


async def by_code(session: AsyncSession, code: str, *, lock: bool = False) -> OrderGroup:
    query = (
        select(OrderGroup)
        .where(OrderGroup.code == code, OrderGroup.expires_at > datetime.now(UTC))
        .options(selectinload(OrderGroup.members))
        .execution_options(populate_existing=True)
    )
    group: OrderGroup | None = await session.scalar(query.with_for_update() if lock else query)
    if group is None:
        raise _missing()
    return group


async def join(
    session: AsyncSession, code: str, name: str, diet: Diet, allergens: list[str]
) -> OrderGroup:
    group = await by_code(session, code, lock=True)
    if len(group.members) >= MAX_FRIENDS:
        raise ApiError(409, "GROUP_FULL", "This group is full.", hint="Ask the host to remove one.")
    session.add(GroupMember(group_id=group.id, name=name, diet=diet, allergens=allergens))
    await session.flush()
    return group


async def remove(session: AsyncSession, host_id: uuid.UUID, member_id: uuid.UUID) -> None:
    group = await mine(session, host_id)
    if group is None or member_id not in {m.id for m in group.members}:
        raise ApiError(404, "MEMBER_NOT_FOUND", "That person isn't in your group.")
    await session.execute(delete(GroupMember).where(GroupMember.id == member_id))


async def choose(session: AsyncSession, host: User) -> Plan:
    """Fill the host's cart with one dish per person. Every add passes the usual checkpoint."""
    group = await mine(session, host.id)
    if group is None:
        raise _missing()
    profile = await session.get(Profile, host.id)
    if profile is None or not profile.city:
        raise ApiError(
            409, "CITY_NEEDED", "Set your city first.", hint="Add your city in the profile."
        )
    members = [
        Member(YOU, profile.diet, frozenset(profile.allergens)),
        *(Member(m.name, m.diet, frozenset(m.allergens)) for m in group.members),
    ]
    rows = await session.scalars(
        select(Restaurant)
        .where(Restaurant.city == profile.city, Restaurant.is_open)
        .options(selectinload(Restaurant.dishes), selectinload(Restaurant.hours))
    )
    origin = await carts.delivery_point(session, host, profile)
    places = [
        Place(
            id=r.id,
            name=r.name,
            rating=float(r.rating),
            distance_km=carts.distance_km(origin, r),
            menu=[Option(dish_facts(d), float(d.rating)) for d in r.dishes],
        )
        for r in rows
        if carts.open_status(r, host).is_open
    ]
    chosen = plan(members, places)
    if chosen is None:
        raise ApiError(
            409,
            "NO_PLACE_FITS_ALL",
            "No open restaurant has something safe for everyone.",
            hint="Try again later, or order separately for whoever is hardest to feed.",
        )
    await carts.clear_cart(session, host, actor="group")
    for pick in chosen.picks:
        await carts.add_item(session, host, pick.dish_id, actor="group")
    return chosen
