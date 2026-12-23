from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime

import httpx
import pytest

from tests.helpers import eval_bearer
from twiggy_api.db.models import OrderStatus as S
from twiggy_api.orders.schemas import OrderView
from twiggy_api.orders.stream import order_events


def _order(status: S, minutes: int) -> OrderView:
    return OrderView(
        order_id=uuid.uuid4(), status=status, restaurant_id="R001", restaurant_name="X", items=[],
        total_paise=1, total_display="₹0.01", deliver_to="x", placed_at=datetime.now(UTC),
        eta_p50_minutes=30, eta_p90_minutes=40, minutes_remaining_p50=minutes,
        minutes_remaining_p90=minutes, can_cancel=False, timeline=[],
    )  # fmt: skip


async def test_only_changes_are_sent_and_the_stream_ends_when_delivered() -> None:
    later = iter([_order(S.PLACED, 30)] * 11 + [_order(S.PLACED, 29), _order(S.DELIVERED, 0)])

    async def read() -> OrderView:
        return next(later)

    frames = [f async for f in order_events(_order(S.PLACED, 30), read, wait=0)]
    orders = [json.loads(f.split("data: ")[1]) for f in frames if f.startswith("event: order")]
    assert [(o["status"], o["minutes_remaining_p50"]) for o in orders] == [
        ("PLACED", 30),
        ("PLACED", 29),
        ("DELIVERED", 0),
    ]
    assert frames.count(": keep-alive\n\n") == 2


@pytest.mark.db
async def test_another_users_order_is_404_before_any_streaming(base_url: str) -> None:
    async with httpx.AsyncClient(base_url=base_url) as c:
        auth = await eval_bearer(c, diet="veg")
        r = await c.get(f"/api/orders/{uuid.uuid4()}/stream", headers=auth)
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "ORDER_NOT_FOUND"
