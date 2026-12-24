"""Search must not slow down as the menu grows, and its SQL must count what Python counted."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from math import ceil
from statistics import median
from typing import Any

import pytest
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from twiggy_api.commerce.search import RestaurantQuery, search_restaurants
from twiggy_api.db.models import Dish, User, VegType
from twiggy_api.mcp_server.search import DishFilter, agent_search

pytestmark = pytest.mark.db


@contextmanager
def counted(engine: AsyncEngine) -> Iterator[list[str]]:
    seen: list[str] = []

    def record(_c: Any, _cur: Any, statement: str, *_: Any) -> None:
        seen.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", record)
    try:
        yield seen
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", record)


async def test_a_search_takes_the_same_few_queries_for_one_result_or_many(
    engine: AsyncEngine, db: async_sessionmaker[AsyncSession], seeded: None
) -> None:
    async with db.begin() as session:
        user = User(email="q@eval.twiggy.invalid", password_hash="x", is_eval=True)
        session.add(user)
        await session.flush()
        counts = []
        for limit in (1, 20):
            with counted(engine) as seen:
                query = RestaurantQuery(city="Delhi")
                found = await agent_search(
                    session, user, query, DishFilter(), limit=limit, dishes_per_restaurant=25
                )
            assert len(found.restaurants) == min(limit, found.total_matches)
            counts.append(len(seen))
    assert counts[0] == counts[1] <= 8, counts


@pytest.mark.parametrize("veg_only", [True, False])
async def test_sql_counts_match_the_menu(
    db: async_sessionmaker[AsyncSession], seeded: None, veg_only: bool
) -> None:
    async with db() as session:
        query = RestaurantQuery(city="Mumbai", veg_only=veg_only, max_price_inr=300, limit=50)
        page = await search_restaurants(session, query)
        assert page.items
        for r in page.items:
            rows = await session.scalars(select(Dish).where(Dish.restaurant_id == r.id))
            menu = list(rows)
            assert r.veg_dish_count == sum(d.veg_type is VegType.VEG for d in menu)
            assert r.min_dish_price_inr == min(d.price_inr for d in menu)
            assert r.eta.breakdown.prep == ceil(median(d.prep_minutes for d in menu))
            fits = [
                d.prep_minutes
                for d in menu
                if d.price_inr <= 300 and (not veg_only or d.veg_type is VegType.VEG)
            ]
            assert (r.fastest_eta is None) == (not fits)
            if r.fastest_eta:
                assert r.fastest_eta.breakdown.prep == min(fits)
