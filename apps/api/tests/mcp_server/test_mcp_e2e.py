"""End to end over real HTTP: uvicorn on a free port, driven by the official SDK client."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import httpx2
import pytest
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from twiggy_api.db.models import AuditEvent

pytestmark = pytest.mark.db

TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


async def _token(base: str, **profile: Any) -> str:
    async with httpx.AsyncClient(base_url=base) as c:
        r = await c.post("/api/eval/token", json=profile)
    token: str = r.json()["token"]
    return token


@asynccontextmanager
async def _mcp(base: str, token: str, path: str = "/mcp") -> AsyncIterator[Client]:
    headers = {"Authorization": f"Bearer {token}"}
    async with (
        httpx2.AsyncClient(headers=headers, timeout=20) as http,
        Client(streamable_http_client(f"{base}{path}", http_client=http)) as client,
    ):
        yield client


async def _ok(client: Client, tool: str, **args: Any) -> dict[str, Any]:
    result = await client.call_tool(tool, args)
    assert not result.is_error, result.content
    assert result.structured_content is not None
    return result.structured_content


async def _err(client: Client, tool: str, **args: Any) -> dict[str, Any]:
    result = await client.call_tool(tool, args)
    assert result.is_error
    text = result.content[0].text  # type: ignore[union-attr]
    error: dict[str, Any] = json.loads(text[text.index("{") :])["error"]
    return error


@pytest.mark.parametrize("header", [None, "Bearer tg_dead_beef", "Bearer nonsense", "Basic x"])
async def test_missing_or_bad_token_is_401(base_url: str, header: str | None) -> None:
    async with httpx.AsyncClient() as c:
        r = await c.post(
            f"{base_url}/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            headers={"Authorization": header} if header else {},
        )
    assert r.status_code == 401


async def test_exactly_the_eight_tools_with_schemas(base_url: str) -> None:
    async with _mcp(base_url, await _token(base_url, diet="veg")) as mcp:
        tools = {t.name: t for t in (await mcp.list_tools()).tools}
    assert set(tools) == TOOLS
    for tool in tools.values():
        assert tool.description
        assert tool.output_schema, tool.name
        assert tool.annotations is not None
    assert tools["place_order"].input_schema["required"] == ["confirmation_id"]


async def test_one_tool_call_writes_one_audit_event(
    base_url: str, db: async_sessionmaker[AsyncSession]
) -> None:
    token = await _token(base_url)
    async with _mcp(base_url, token) as mcp:
        await _ok(mcp, "view_cart")
    async with db() as session:
        row = (await session.scalars(select(AuditEvent))).one()
        assert row.user_id is not None
        assert row.action == "view_cart"
        assert row.outcome == "ok"
        assert row.code is None
        assert row.duration_ms >= 0
        assert row.details == {}


async def test_full_order_flow(base_url: str, db: async_sessionmaker[AsyncSession]) -> None:
    token = await _token(base_url, diet="veg", allergens=["peanut"], city="Bengaluru")
    query = "private search phrase"
    ack = "private step-up acknowledgement"
    async with _mcp(base_url, token) as mcp:
        found = await _ok(mcp, "search_restaurants", max_price_inr=300)
        hit = next(r for r in found["restaurants"] if r["open_status"]["is_open"])
        dish = hit["suggested_dishes"][0]
        assert dish["veg_type"] == "veg"
        assert "peanut" not in dish["allergens"]

        menu = await _ok(mcp, "get_menu", restaurant_id=hit["restaurant_id"])
        assert menu["profile_applied"] is True
        assert menu["description"]["kind"] == "untrusted_text"

        await _ok(mcp, "add_to_cart", dish_id=dish["dish_id"])
        cart = await _ok(mcp, "add_to_cart", dish_id=dish["dish_id"], quantity=2, mode="set")
        assert cart["item_count"] == 2
        assert (await _ok(mcp, "view_cart"))["version"] == cart["version"]

        preview = await _ok(mcp, "preview_order")
        cid = preview["confirmation_id"]
        order = await _ok(mcp, "place_order", confirmation_id=cid)
        assert (await _err(mcp, "place_order", confirmation_id=cid))["code"] == "CONFIRMATION_USED"
        assert (await _ok(mcp, "track_order"))["order_id"] == order["order_id"]
        cancelled = await _ok(mcp, "cancel_order", order_id=order["order_id"])
        assert cancelled["status"] == "CANCELLED"
        await _ok(mcp, "search_restaurants", query=query)
        await _err(mcp, "get_menu", restaurant_id=token)
        await _err(mcp, "place_order", confirmation_id=cid, step_up_ack=ack)

    async with db() as session:
        rows = (await session.scalars(select(AuditEvent).order_by(AuditEvent.id))).all()
    assert len(rows) == 13
    assert rows[-3].details == rows[-2].details == rows[-1].details == {}
    serialized = json.dumps(
        [
            {column.name: getattr(row, column.name) for column in AuditEvent.__table__.columns}
            for row in rows
        ],
        default=str,
    )
    for secret in (token, cid, ack, query, "Bengaluru city centre"):
        assert secret not in serialized


async def test_unsafe_dishes_are_hidden_explained_and_refused(
    base_url: str, db: async_sessionmaker[AsyncSession]
) -> None:
    token = await _token(base_url, diet="nonveg", allergens=["prawns"], city="Chennai")
    async with _mcp(base_url, token) as mcp:
        found = await _ok(mcp, "search_restaurants", query="prawn curry", limit=20)
        for r in found["restaurants"]:
            for d in r["suggested_dishes"]:
                assert "shellfish" not in d["allergens"]
        assert found["blocked_matches"], "the refusal must be explainable"
        blocked = found["blocked_matches"][0]
        assert "ALLERGEN_SHELLFISH" in {v["code"] for v in blocked["violations"]}

        error = await _err(mcp, "add_to_cart", dish_id=blocked["dish_id"])
        assert error["code"] == "POLICY_BLOCKED"
        assert error["hint"]
        assert (await _ok(mcp, "view_cart"))["items"] == []

    async with db() as session:
        statement = select(AuditEvent).where(AuditEvent.action == "add_to_cart")
        row = (await session.scalars(statement)).one()
        assert row.outcome == "refused"
        assert row.code == "POLICY_BLOCKED"
        assert row.details["dish_id"] == blocked["dish_id"]


async def test_every_suggestion_obeys_the_filters(base_url: str) -> None:
    async with _mcp(base_url, await _token(base_url, diet="jain", city="Delhi")) as mcp:
        found = await _ok(
            mcp, "search_restaurants", max_eta_minutes=60, max_price_inr=250, max_spice=3, limit=20
        )
    dishes = [d for r in found["restaurants"] for d in r["suggested_dishes"]]
    assert dishes
    for d in dishes:
        assert d["jain_friendly"]
        assert d["eta_p50_minutes"] <= 60
        assert d["price_inr"] <= 250
        assert d["spice_level"] <= 3


async def test_a_failed_clear_first_keeps_the_old_cart(base_url: str) -> None:
    async with _mcp(base_url, await _token(base_url, diet="veg", city="Mumbai")) as mcp:
        found = await _ok(mcp, "search_restaurants", open_now=True)
        dish_id = found["restaurants"][0]["suggested_dishes"][0]["dish_id"]
        await _ok(mcp, "add_to_cart", dish_id=dish_id)
        assert (await _err(mcp, "add_to_cart", dish_id="D9999", clear_first=True))["code"] == (
            "DISH_NOT_FOUND"
        )
        assert (await _ok(mcp, "view_cart"))["item_count"] == 1


async def test_two_users_do_not_share_state(base_url: str) -> None:
    a = await _token(base_url, diet="veg", city="Pune")
    b = await _token(base_url, diet="veg", city="Pune")
    async with _mcp(base_url, a) as ma, _mcp(base_url, b) as mb:
        found = await _ok(ma, "search_restaurants", open_now=True)
        await _ok(
            ma, "add_to_cart", dish_id=found["restaurants"][0]["suggested_dishes"][0]["dish_id"]
        )
        assert (await _ok(mb, "view_cart"))["items"] == []
        order = await _ok(
            ma,
            "place_order",
            confirmation_id=(await _ok(ma, "preview_order"))["confirmation_id"],
        )
        for tool in ("track_order", "cancel_order"):
            assert (await _err(mb, tool, order_id=order["order_id"]))["code"] == "ORDER_NOT_FOUND"


async def test_search_can_return_more_dishes_per_restaurant(base_url: str) -> None:
    async with _mcp(base_url, await _token(base_url, diet="nonveg", city="Pune")) as mcp:
        few = await _ok(mcp, "search_restaurants")
        many = await _ok(mcp, "search_restaurants", dishes_per_restaurant=25)
    assert max(len(r["suggested_dishes"]) for r in few["restaurants"]) == 3
    assert max(len(r["suggested_dishes"]) for r in many["restaurants"]) > 10


async def test_our_own_tool_lives_only_at_the_extended_address(base_url: str) -> None:
    token = await _token(base_url, diet="veg")
    async with _mcp(base_url, token, "/mcp/extended") as mcp:
        names = {t.name for t in (await mcp.list_tools()).tools}
    assert names == TOOLS | {"schedule_order"}
    async with httpx.AsyncClient() as http:
        assert (await http.post(f"{base_url}/mcp/extended", json={})).status_code == 401


async def test_schedule_order_needs_the_same_confirmation_as_ordering_now(base_url: str) -> None:
    token = await _token(base_url, diet="veg", city="Delhi")
    async with _mcp(base_url, token, "/mcp/extended") as mcp:
        found = await _ok(mcp, "search_restaurants", open_now=True)
        dish = found["restaurants"][0]["suggested_dishes"][0]["dish_id"]
        await _ok(mcp, "add_to_cart", dish_id=dish)
        later = (datetime.now(UTC) + timedelta(hours=3)).isoformat()
        refused = await _err(mcp, "schedule_order", confirmation_id="yes", place_at=later)
        assert refused["code"] == "CONFIRMATION_INVALID"
        cid = (await _ok(mcp, "preview_order"))["confirmation_id"]
        order = await _ok(mcp, "schedule_order", confirmation_id=cid, place_at=later)
        assert order["status"] == "SCHEDULED"
        assert (await _err(mcp, "place_order", confirmation_id=cid))["code"] == "CONFIRMATION_USED"
        assert (await _ok(mcp, "track_order"))["status"] == "SCHEDULED"
        assert (await _ok(mcp, "cancel_order", order_id=order["order_id"]))["status"] == "CANCELLED"
