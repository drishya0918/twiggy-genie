"""Test users skip opening hours, and nothing else; real users never skip them."""

from __future__ import annotations

from datetime import datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tests.helpers import eval_bearer
from twiggy_api.commerce.hours import IST
from twiggy_api.db.models import Dish, OpeningHours, Restaurant

pytestmark = pytest.mark.db


async def _dish(db: async_sessionmaker[AsyncSession], *, is_open: bool) -> Dish:
    async with db() as s:
        dish = await s.scalar(
            select(Dish).join(Restaurant).where(Restaurant.is_open.is_(is_open)).order_by(Dish.id)
        )
    assert dish is not None
    return dish


@pytest.fixture
async def outside_hours(db: async_sessionmaker[AsyncSession], seeded: None) -> None:
    """Every restaurant opens only three days from now."""
    async with db.begin() as s:
        await s.execute(update(OpeningHours).values(weekday=(datetime.now(IST).weekday() + 3) % 7))


async def test_test_user_can_order_outside_hours(
    client: AsyncClient, db: async_sessionmaker[AsyncSession], outside_hours: None
) -> None:
    dish = await _dish(db, is_open=True)
    auth = await eval_bearer(client, diet="nonveg", city="Bengaluru")
    menu = (await client.get(f"/api/restaurants/{dish.restaurant_id}/menu", headers=auth)).json()
    assert menu["open_status"]["is_open"] is True
    added = await client.post("/api/cart/items", json={"dish_id": dish.id}, headers=auth)
    assert added.status_code == 200, added.text
    preview = await client.post("/api/orders/preview", headers=auth)
    body = {"confirmation_id": preview.json()["confirmation_id"]}
    placed = await client.post("/api/orders", json=body, headers=auth)
    assert placed.status_code == 201, placed.text


async def test_test_user_cannot_order_from_an_operator_closed_restaurant(
    client: AsyncClient, db: async_sessionmaker[AsyncSession], outside_hours: None
) -> None:
    dish = await _dish(db, is_open=False)
    auth = await eval_bearer(client, diet="nonveg")
    r = await client.post("/api/cart/items", json={"dish_id": dish.id}, headers=auth)
    assert r.json()["error"]["code"] == "RESTAURANT_CLOSED"


async def test_real_user_is_held_to_hours(
    client: AsyncClient, db: async_sessionmaker[AsyncSession], outside_hours: None
) -> None:
    dish = await _dish(db, is_open=True)
    creds = {"email": "real@example.com", "password": "tandoori-sunset-42"}
    token = (await client.post("/api/auth/signup", json=creds)).json()["access_token"]
    auth = {"Authorization": f"Bearer {token}"}
    r = await client.post("/api/cart/items", json={"dish_id": dish.id}, headers=auth)
    assert r.json()["error"]["code"] == "RESTAURANT_CLOSED"
    assert r.json()["error"]["details"]["next_opens_at"]
