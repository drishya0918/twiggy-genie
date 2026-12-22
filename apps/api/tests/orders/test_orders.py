"""Every way we can think of to place an order without a valid yes, and why it fails."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tests.helpers import eval_bearer
from twiggy_api.db.models import Dish, Order, Restaurant, VegType

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("always_open")]
Db = async_sessionmaker[AsyncSession]


async def _dish(db: Db, *, max_price: int = 200) -> Dish:
    async with db() as s:
        dish = await s.scalar(
            select(Dish)
            .join(Restaurant)
            .where(
                Restaurant.is_open.is_(True),
                Restaurant.city == "Bengaluru",
                Dish.veg_type == VegType.VEG,
                Dish.price_inr <= max_price,
            )
            .order_by(Dish.id)
        )
    assert dish is not None
    return dish


async def _ready(client: AsyncClient, db: Db, qty: int = 1, **profile: Any) -> dict[str, str]:
    auth = await eval_bearer(client, **{"diet": "nonveg", "city": "Bengaluru", **profile})
    dish = await _dish(db)
    body = {"dish_id": dish.id, "quantity": qty}
    r = await client.post("/api/cart/items", json=body, headers=auth)
    assert r.status_code == 200, r.text
    return auth


async def _preview(client: AsyncClient, auth: dict[str, str]) -> dict[str, Any]:
    r = await client.post("/api/orders/preview", headers=auth)
    assert r.status_code == 200, r.text
    out: dict[str, Any] = r.json()
    return out


async def _place(client: AsyncClient, auth: dict[str, str], cid: str, **kw: Any) -> Response:
    return await client.post("/api/orders", json={"confirmation_id": cid, **kw}, headers=auth)


def _code(r: Response) -> str:
    code: str = r.json()["error"]["code"]
    return code


async def _order_count(db: Db) -> int:
    async with db() as s:
        return await s.scalar(select(func.count(Order.id))) or 0


async def test_happy_path_and_replay(client: AsyncClient, db: Db) -> None:
    auth = await _ready(client, db)
    preview = await _preview(client, auth)
    assert preview["deliver_to"]["city"] == "Bengaluru"
    placed = await _place(client, auth, preview["confirmation_id"])
    assert placed.status_code == 201, placed.text
    order = placed.json()
    assert order["status"] == "PLACED"
    assert order["total_paise"] == preview["pricing"]["total_paise"]
    assert (await client.get("/api/cart", headers=auth)).json()["items"] == []

    replay = await _place(client, auth, preview["confirmation_id"])
    assert replay.status_code == 409
    assert _code(replay) == "CONFIRMATION_USED"
    assert await _order_count(db) == 1


async def test_concurrent_placement_creates_one_order(client: AsyncClient, db: Db) -> None:
    auth = await _ready(client, db)
    cid = (await _preview(client, auth))["confirmation_id"]
    results = await asyncio.gather(*(_place(client, auth, cid) for _ in range(5)))
    assert sorted(r.status_code for r in results) == [201, 409, 409, 409, 409]
    assert {_code(r) for r in results if r.status_code == 409} == {"CONFIRMATION_USED"}
    assert await _order_count(db) == 1


async def test_cart_change_and_address_change_invalidate(client: AsyncClient, db: Db) -> None:
    auth = await _ready(client, db)
    cid = (await _preview(client, auth))["confirmation_id"]
    dish = await _dish(db)
    await client.patch(f"/api/cart/items/{dish.id}", json={"quantity": 2}, headers=auth)
    assert _code(await _place(client, auth, cid)) == "CART_CHANGED"

    cid = (await _preview(client, auth))["confirmation_id"]
    hijack = {"label": "x", "line": "221B Baker Street", "city": "Bengaluru", "make_default": True}
    assert (await client.post("/api/profile/addresses", json=hijack, headers=auth)).is_success
    assert _code(await _place(client, auth, cid)) == "CART_CHANGED"

    await client.delete("/api/cart", headers=auth)
    assert _code(await _place(client, auth, cid)) == "CART_CHANGED"
    assert await _order_count(db) == 0


async def test_forged_missing_or_foreign_confirmation(client: AsyncClient, db: Db) -> None:
    a = await _ready(client, db)
    b = await _ready(client, db)
    cid = (await _preview(client, a))["confirmation_id"]
    for bad in ("yes", "cf_x.y", cid[:-6] + "AAAAAA"):
        assert _code(await _place(client, a, bad)) == "CONFIRMATION_INVALID"
    assert _code(await _place(client, b, cid)) == "CONFIRMATION_INVALID"
    assert (await client.post("/api/orders", json={}, headers=a)).status_code == 422
    assert await _order_count(db) == 0


async def test_expired_confirmation(
    client: AsyncClient, db: Db, monkeypatch: pytest.MonkeyPatch
) -> None:
    auth = await _ready(client, db)
    cid = (await _preview(client, auth))["confirmation_id"]

    class Later(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> Later:
            return cls.fromtimestamp((datetime.now(UTC) + timedelta(minutes=6)).timestamp(), tz)

    monkeypatch.setattr("twiggy_api.orders.service.datetime", Later)
    assert _code(await _place(client, auth, cid)) == "CONFIRMATION_EXPIRED"


async def test_restaurant_closing_after_preview(client: AsyncClient, db: Db) -> None:
    auth = await _ready(client, db)
    cid = (await _preview(client, auth))["confirmation_id"]
    async with db.begin() as s:
        await s.execute(text("UPDATE restaurants SET is_open=false"))
    assert _code(await _place(client, auth, cid)) == "RESTAURANT_CLOSED"
    assert _code(await client.post("/api/orders/preview", headers=auth)) == "RESTAURANT_CLOSED"


async def test_profile_change_after_preview_is_rechecked(client: AsyncClient, db: Db) -> None:
    """Checkpoint 3: a dish that became unsafe after it was added can't be ordered."""
    auth = await _ready(client, db)
    cid = (await _preview(client, auth))["confirmation_id"]
    dish = await _dish(db)
    async with db.begin() as s:
        await s.execute(
            text("UPDATE dishes SET allergens = ARRAY['peanut'] WHERE id = :id"), {"id": dish.id}
        )
    patch = await client.patch("/api/profile", json={"allergens": ["groundnut"]}, headers=auth)
    assert patch.is_success
    assert _code(await _place(client, auth, cid)) == "POLICY_BLOCKED"
    assert await _order_count(db) == 0


async def test_step_up_does_not_burn_the_confirmation(client: AsyncClient, db: Db) -> None:
    auth = await _ready(client, db, qty=20)
    preview = await _preview(client, auth)
    assert preview["step_up_required"] is True
    cid = preview["confirmation_id"]
    asked = await _place(client, auth, cid)
    assert _code(asked) == "STEP_UP_REQUIRED"
    amount = asked.json()["error"]["details"]["amount_inr"]
    assert amount > 2000
    assert _code(await _place(client, auth, cid, step_up_ack="yes")) == "STEP_UP_REQUIRED"
    assert _code(await _place(client, auth, cid, step_up_ack=str(amount - 1))) == "STEP_UP_REQUIRED"
    assert (await _place(client, auth, cid, step_up_ack=str(amount))).status_code == 201


async def test_track_cancel_and_isolation(client: AsyncClient, db: Db) -> None:
    a = await _ready(client, db)
    b = await eval_bearer(client, diet="veg")
    order = (await _place(client, a, (await _preview(client, a))["confirmation_id"])).json()
    url = f"/api/orders/{order['order_id']}"
    assert (await client.get(url, headers=b)).status_code == 404
    assert (await client.post(f"{url}/cancel", headers=b)).status_code == 404
    assert (await client.get("/api/orders", headers=b)).json() == []

    cancelled = (await client.post(f"{url}/cancel", headers=a)).json()
    assert cancelled["status"] == "CANCELLED"
    assert [e["status"] for e in cancelled["timeline"]] == ["PLACED", "CANCELLED"]
    assert _code(await client.post(f"{url}/cancel", headers=a)) == "CANNOT_CANCEL"


async def test_simulator_catches_up_to_delivered(client: AsyncClient, db: Db) -> None:
    auth = await _ready(client, db)
    order = (await _place(client, auth, (await _preview(client, auth))["confirmation_id"])).json()
    async with db.begin() as s:
        await s.execute(text("UPDATE orders SET created_at = created_at - interval '1 day'"))
    url = f"/api/orders/{order['order_id']}"
    for _ in range(2):  # the second read must not add events
        done = (await client.get(url, headers=auth)).json()
        assert [e["status"] for e in done["timeline"]] == [
            "PLACED",
            "ACCEPTED",
            "PREPARING",
            "OUT_FOR_DELIVERY",
            "DELIVERED",
        ]
    assert _code(await client.post(f"{url}/cancel", headers=auth)) == "CANNOT_CANCEL"
