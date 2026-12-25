"""Scheduled orders with the clock in our hands. A yes given now must still hold later."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import UTC, datetime, time, timedelta
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import text, update

from tests.orders.test_orders import Db, _code, _dish, _preview, _ready
from twiggy_api.commerce.hours import IST
from twiggy_api.db.models import Dish, Restaurant
from twiggy_api.mcp_server.context import use_session_factory
from twiggy_api.orders import scheduler, service

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("always_open")]
At = Callable[[datetime], None]
IN_THREE_HOURS = timedelta(hours=3)


@pytest.fixture
def at(monkeypatch: pytest.MonkeyPatch) -> At:
    """Move the orders clock."""
    return lambda when: monkeypatch.setattr(service, "utcnow", lambda: when)


@pytest.fixture
def background(db: Db) -> Iterator[None]:
    use_session_factory(db)
    yield
    use_session_factory(None)


async def _schedule(
    client: AsyncClient, auth: dict[str, str], when: datetime | str, **kw: Any
) -> Response:
    cid = (await _preview(client, auth))["confirmation_id"]
    place_at = when if isinstance(when, str) else when.isoformat()
    body = {"confirmation_id": cid, "place_at": place_at, **kw}
    return await client.post("/api/orders/schedule", json=body, headers=auth)


async def _waiting(client: AsyncClient, db: Db) -> tuple[dict[str, str], str, datetime]:
    auth = await _ready(client, db)
    when = datetime.now(UTC) + IN_THREE_HOURS
    made = await _schedule(client, auth, when)
    assert made.status_code == 201, made.text
    assert made.json()["status"] == "SCHEDULED"
    return auth, made.json()["order_id"], when


async def _look(client: AsyncClient, auth: dict[str, str], order_id: str) -> dict[str, Any]:
    out: dict[str, Any] = (await client.get(f"/api/orders/{order_id}", headers=auth)).json()
    return out


async def test_it_waits_then_goes_out_at_exactly_its_time(
    client: AsyncClient, db: Db, at: At
) -> None:
    auth, order_id, when = await _waiting(client, db)
    at(when - timedelta(seconds=1))
    early = await _look(client, auth, order_id)
    assert (early["status"], early["can_cancel"]) == ("SCHEDULED", True)
    assert early["minutes_remaining_p50"] == early["eta_p50_minutes"]

    at(when + timedelta(seconds=5))
    sent = await _look(client, auth, order_id)
    assert sent["status"] == "PLACED"
    assert datetime.fromisoformat(sent["placed_at"]) == when
    assert [e["status"] for e in sent["timeline"]] == ["SCHEDULED", "PLACED"]
    at(when + timedelta(minutes=14))
    assert (await _look(client, auth, order_id))["status"] == "DELIVERED"


async def test_it_goes_out_even_when_nobody_is_looking(
    client: AsyncClient, db: Db, at: At, background: None
) -> None:
    auth, order_id, when = await _waiting(client, db)
    at(when - timedelta(minutes=1))
    await scheduler.release_due()
    assert (await _look(client, auth, order_id))["status"] == "SCHEDULED"
    at(when)
    assert await scheduler.release_due() >= 1
    assert await scheduler.release_due() == 0, "an order is only ever sent once"
    assert (await _look(client, auth, order_id))["status"] == "PLACED"


async def _reason(client: AsyncClient, auth: dict[str, str], order_id: str) -> str:
    order = await _look(client, auth, order_id)
    assert order["status"] == "CANCELLED", order["status"]
    note: str = order["timeline"][-1]["note"]
    return note


async def test_a_changed_price_cancels_it(client: AsyncClient, db: Db, at: At) -> None:
    auth, order_id, when = await _waiting(client, db)
    dish = await _dish(db)
    async with db.begin() as s:
        await s.execute(update(Dish).where(Dish.id == dish.id).values(price_inr=dish.price_inr + 1))
    at(when)
    try:
        assert "The total changed from" in await _reason(client, auth, order_id)
    finally:
        async with db.begin() as s:
            await s.execute(update(Dish).where(Dish.id == dish.id).values(price_inr=dish.price_inr))


async def test_a_closed_restaurant_cancels_it(client: AsyncClient, db: Db, at: At) -> None:
    auth, order_id, when = await _waiting(client, db)
    dish = await _dish(db)
    place = update(Restaurant).where(Restaurant.id == dish.restaurant_id)
    async with db.begin() as s:
        await s.execute(place.values(is_open=False))
    at(when)
    try:
        assert (await _reason(client, auth, order_id)).endswith("is closed.")
    finally:
        async with db.begin() as s:
            await s.execute(place.values(is_open=True))


async def test_an_allergy_added_since_cancels_it(client: AsyncClient, db: Db, at: At) -> None:
    auth = await _ready(client, db)
    async with db.begin() as s:  # give the dish something to be allergic to, for this test
        dish = await _dish(db)
        await s.execute(update(Dish).where(Dish.id == dish.id).values(allergens=["sesame"]))
    when = datetime.now(UTC) + IN_THREE_HOURS
    order_id = (await _schedule(client, auth, when)).json()["order_id"]
    await client.patch("/api/profile", json={"allergens": ["sesame"]}, headers=auth)
    at(when)
    try:
        assert "sesame" in await _reason(client, auth, order_id)
    finally:
        async with db.begin() as s:
            await s.execute(
                update(Dish).where(Dish.id == dish.id).values(allergens=list(dish.allergens))
            )


async def test_after_a_long_outage_it_is_cancelled_not_sent_late(
    client: AsyncClient, db: Db, at: At
) -> None:
    auth, order_id, when = await _waiting(client, db)
    at(when + timedelta(minutes=16))
    assert "on time" in await _reason(client, auth, order_id)


async def test_it_can_be_cancelled_before_its_time(client: AsyncClient, db: Db, at: At) -> None:
    auth, order_id, when = await _waiting(client, db)
    done = await client.post(f"/api/orders/{order_id}/cancel", headers=auth)
    assert done.json()["status"] == "CANCELLED"
    at(when + timedelta(minutes=1))
    assert (await _look(client, auth, order_id))["status"] == "CANCELLED"


@pytest.mark.parametrize("ahead", [timedelta(minutes=-5), timedelta(0), timedelta(days=8)])
async def test_times_out_of_range_are_refused_and_keep_the_yes(
    client: AsyncClient, db: Db, ahead: timedelta
) -> None:
    auth = await _ready(client, db)
    preview = await _preview(client, auth)
    body = {"confirmation_id": preview["confirmation_id"]}
    late = {**body, "place_at": (datetime.now(UTC) + ahead).isoformat()}
    refused = await client.post("/api/orders/schedule", json=late, headers=auth)
    assert _code(refused) == "SCHEDULE_OUT_OF_RANGE"
    assert (await client.post("/api/orders", json=body, headers=auth)).status_code == 201


async def test_a_time_without_a_zone_means_india(client: AsyncClient, db: Db) -> None:
    auth = await _ready(client, db)
    when = (datetime.now(IST) + IN_THREE_HOURS).replace(microsecond=0)
    made = (await _schedule(client, auth, when.replace(tzinfo=None).isoformat())).json()
    assert datetime.fromisoformat(made["scheduled_for"]) == when


async def test_the_restaurant_must_be_open_at_that_time(client: AsyncClient, db: Db) -> None:
    """Open now, closed in three hours. Test users ignore hours, so use an ordinary customer."""
    auth = await _ready(client, db)
    restaurant = (await _dish(db)).restaurant_id
    now = datetime.now(IST)
    hours = text("UPDATE opening_hours SET opens_at=:o, closes_at=:c WHERE restaurant_id=:r")
    ordinary = text(
        "UPDATE users SET is_eval = false "
        "WHERE id = (SELECT id FROM users ORDER BY created_at DESC LIMIT 1)"
    )
    async with db.begin() as s:
        await s.execute(ordinary)
        opens, closes = (now - timedelta(hours=1)).time(), (now + timedelta(hours=1)).time()
        await s.execute(hours, {"o": opens, "c": closes, "r": restaurant})
    try:
        refused = await _schedule(client, auth, now + IN_THREE_HOURS)
        assert _code(refused) == "RESTAURANT_CLOSED"
        assert "at that time" in refused.json()["error"]["message"]
        soon = await _schedule(client, auth, now + timedelta(minutes=30))
        assert soon.status_code == 201, soon.text
    finally:
        async with db.begin() as s:
            await s.execute(hours, {"o": time.min, "c": time.min, "r": restaurant})
