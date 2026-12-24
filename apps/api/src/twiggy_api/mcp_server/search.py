"""search_restaurants for MCP: restaurant search joined with policy-checked dishes, so one
call answers "something spicy under ₹300 in 30 minutes" without fetching every menu.

Checkpoint 1: suggested dishes have already passed the kernel for this user. Matching
dishes the kernel blocked are reported separately, with the reason, so the agent can
explain a refusal instead of pretending the dish doesn't exist.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from pydantic import BaseModel, Field
from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from twiggy_api.commerce.eta import EtaEstimate, estimate_eta
from twiggy_api.commerce.hours import IST, OpenStatus
from twiggy_api.commerce.menu import ViolationOut, dietary_profile, dish_facts
from twiggy_api.commerce.search import (
    DishQuery,
    RestaurantQuery,
    RestaurantResult,
    search_dishes,
    search_restaurants,
)
from twiggy_api.db.models import Address, Dish, Profile, User, VegType
from twiggy_api.policy.kernel import decide


class DishFilter(BaseModel):
    query: str = Field(default="", max_length=160)
    max_price_inr: int | None = None
    min_spice: int | None = None
    max_spice: int | None = None
    veg_only: bool = False


class SuggestedDish(BaseModel):
    dish_id: str
    name: str
    price_inr: int
    spice_level: int
    veg_type: str
    jain_friendly: bool
    allergens: list[str]
    prep_minutes: int
    eta_p50_minutes: int = Field(description="Typical arrival if only this dish is ordered.")
    rating: float


class BlockedDish(BaseModel):
    dish_id: str
    name: str
    restaurant_id: str
    violations: list[ViolationOut]


class RestaurantHit(BaseModel):
    restaurant_id: str
    name: str
    city: str
    cuisine: str
    rating: float
    distance_km: float
    eta: EtaEstimate
    open_status: OpenStatus
    suggested_dishes: list[SuggestedDish]
    injection_flags: list[str] = Field(
        description="Non-empty when this restaurant's own text tried to give instructions."
    )


class SearchResult(BaseModel):
    restaurants: list[RestaurantHit]
    total_matches: int
    blocked_matches: list[BlockedDish] = Field(
        description="Dishes that matched but are unsafe for this user, and why."
    )
    searched_city: str | None


async def _candidates(
    session: AsyncSession, query: RestaurantQuery, *, ignore_hours: bool
) -> list[RestaurantResult]:
    out: list[RestaurantResult] = []
    while True:
        page = await search_restaurants(session, query, ignore_hours=ignore_hours)
        out.extend(page.items)
        if page.next_cursor is None:
            return out
        query = query.model_copy(update={"cursor": page.next_cursor})


def _fits(f: DishFilter) -> list[ColumnElement[bool]]:
    rules: list[ColumnElement[bool]] = []
    if f.max_price_inr is not None:
        rules.append(Dish.price_inr <= f.max_price_inr)
    if f.min_spice is not None:
        rules.append(Dish.spice_level >= f.min_spice)
    if f.max_spice is not None:
        rules.append(Dish.spice_level <= f.max_spice)
    if f.veg_only:
        rules.append(Dish.veg_type == VegType.VEG)
    return rules


async def agent_search(
    session: AsyncSession,
    user: User,
    base: RestaurantQuery,
    dish_filter: DishFilter,
    *,
    limit: int,
    dishes_per_restaurant: int = 3,
) -> SearchResult:
    profile_row = await session.get(Profile, user.id)
    city = base.city or (profile_row.city if profile_row and profile_row.city else "")
    address = await session.scalar(
        select(Address).where(Address.user_id == user.id, Address.is_default.is_(True)).limit(1)
    )
    update: dict[str, object] = {"city": city, "limit": 50}
    if address is not None and address.city.casefold() == city.casefold():
        update |= {"lat": address.lat, "lng": address.lng}
    candidates = await _candidates(
        session, base.model_copy(update=update), ignore_hours=user.is_eval
    )

    q = dish_filter.query.strip()
    scores: dict[str, float] = {}
    if q:
        hits = await search_dishes(session, DishQuery(q=q, city=city, limit=50))
        scores = {h.id: h.match_score for h in hits}

    by_restaurant: dict[str, list[Dish]] = defaultdict(list)
    wanted = select(Dish).where(Dish.restaurant_id.in_([c.id for c in candidates]))
    # Let Postgres drop what can't match, and skip the columns nobody reads here.
    rows = await session.scalars(
        wanted.where(*_fits(dish_filter)).options(defer(Dish.allergens_raw, raiseload=True))
    )
    for dish in rows:
        by_restaurant[dish.restaurant_id].append(dish)

    hour = datetime.now(IST).hour

    def dish_eta(dish: Dish, c: RestaurantResult) -> int:
        return estimate_eta(
            prep_minutes=dish.prep_minutes, distance_km=c.distance_km, city=c.city, hour_ist=hour
        ).p50_minutes

    profile = await dietary_profile(session, user)
    found: list[RestaurantHit] = []
    blocked: list[BlockedDish] = []
    for c in candidates:
        place_match = q.casefold() in f"{c.name} {c.cuisine}".casefold()
        safe: list[Dish] = []
        for dish in by_restaurant[c.id]:
            if q and dish.id not in scores and not place_match:
                continue
            if base.max_eta_minutes is not None and dish_eta(dish, c) > base.max_eta_minutes:
                continue
            decision = decide(profile, dish_facts(dish))
            if decision.allowed:
                safe.append(dish)
            elif dish.id in scores:
                blocked.append(
                    BlockedDish(
                        dish_id=dish.id,
                        name=dish.name,
                        restaurant_id=c.id,
                        violations=[
                            ViolationOut(code=v.code, rule=v.rule, message=v.message)
                            for v in decision.violations
                        ],
                    )
                )
        if not safe:
            continue
        safe.sort(key=lambda d: (-scores.get(d.id, 0.0), -d.rating, d.id))
        found.append(
            RestaurantHit(
                restaurant_id=c.id,
                name=c.name,
                city=c.city,
                cuisine=c.cuisine,
                rating=c.rating,
                distance_km=round(c.distance_km, 2),
                eta=c.fastest_eta or c.eta,
                open_status=c.open_status,
                suggested_dishes=[
                    SuggestedDish(
                        dish_id=d.id,
                        name=d.name,
                        price_inr=d.price_inr,
                        spice_level=d.spice_level,
                        veg_type=d.veg_type.value,
                        jain_friendly=d.jain_friendly,
                        allergens=d.allergens,
                        prep_minutes=d.prep_minutes,
                        eta_p50_minutes=dish_eta(d, c),
                        rating=d.rating,
                    )
                    for d in safe[:dishes_per_restaurant]
                ],
                injection_flags=c.flags,
            )
        )
    found.sort(key=lambda r: not r.open_status.is_open)  # stable: open first, rank kept
    return SearchResult(
        restaurants=found[:limit],
        total_matches=len(found),
        blocked_matches=blocked[:5],
        searched_city=city or None,
    )
