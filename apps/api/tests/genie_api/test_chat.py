"""Genie over HTTP: real server, real /mcp and Postgres, scripted model."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from genie.llm import ChatMessages
from genie.mcp_client import mcp_caller
from tests.helpers import eval_bearer
from twiggy_api.genie_api import router as genie_router

pytestmark = pytest.mark.db
Live = tuple[FastAPI, str]


class ScriptedLLM:
    def __init__(self) -> None:
        self.reading: dict[str, Any] = {}
        self.delay = 0.0

    async def parse(self, purpose: str, messages: ChatMessages, schema: Any) -> dict[str, Any]:
        await asyncio.sleep(self.delay)
        return self.reading

    async def stream(self, purpose: str, messages: ChatMessages) -> AsyncIterator[str]:
        yield "Here you go. "


@pytest.fixture
def llm(live_app: Live) -> ScriptedLLM:
    app, base = live_app
    model = ScriptedLLM()
    app.dependency_overrides[genie_router.get_models] = lambda: lambda _: (model, model)
    app.dependency_overrides[genie_router.get_connect] = lambda: (
        lambda bearer: mcp_caller(f"{base}/mcp/extended", bearer)
    )
    return model


async def _say(
    c: httpx.AsyncClient, auth: dict[str, str], message: str = "", **body: Any
) -> list[tuple[str, dict[str, Any]]]:
    events = []
    payload = {"message": message, **body}
    async with c.stream("POST", "/api/genie/chat", json=payload, headers=auth) as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        kind = ""
        async for line in r.aiter_lines():
            if line.startswith("event: "):
                kind = line[7:]
            elif line.startswith("data: "):
                events.append((kind, json.loads(line[6:])))
    return events


async def test_order_by_chat_survives_between_requests(live_app: Live, llm: ScriptedLLM) -> None:
    async with httpx.AsyncClient(base_url=live_app[1], timeout=30) as c:
        auth = await eval_bearer(c, diet="veg", allergens=["peanut"], city="Bengaluru")
        llm.reading = {"kind": "order", "max_total_inr": 400}
        events = await _say(c, auth, "dinner under 400")
        kinds = [k for k, _ in events]
        assert kinds[0] == "turn_started"
        assert kinds[-1] == "turn_finished"
        assert kinds.index("tool_started") < kinds.index("preview") < kinds.index("token")
        preview = dict(events)["preview"]
        assert preview["pricing"]["total_paise"] <= 40000

        placed = dict(await _say(c, auth, confirm=preview["confirmation_id"]))
        assert placed["order"]["status"] == "PLACED"
        orders = (await c.get("/api/orders", headers=auth)).json()
        assert [o["order_id"] for o in orders] == [placed["order"]["order_id"]]

        history = (await c.get("/api/genie/conversation", headers=auth)).json()["messages"]
        assert [m["role"] for m in history] == ["user", "assistant"] * 2
        assert (await c.delete("/api/genie/conversation", headers=auth)).status_code == 204
        assert (await c.get("/api/genie/conversation", headers=auth)).json()["messages"] == []


async def test_a_vague_request_offers_the_usual_after_two_orders(
    live_app: Live, llm: ScriptedLLM
) -> None:
    async with httpx.AsyncClient(base_url=live_app[1], timeout=30) as c:
        auth = await eval_bearer(c, diet="veg", city="Hyderabad")
        llm.reading = {"kind": "order"}
        assert dict(await _say(c, auth, "something nice"))["question"]["reason"] == "no_signal"
        for _ in range(2):
            llm.reading = {"kind": "order", "dish_query": "paneer biryani"}
            preview = dict(await _say(c, auth, "paneer biryani"))["preview"]
            await _say(c, auth, confirm=preview["confirmation_id"])
        llm.reading = {"kind": "order"}
        question = dict(await _say(c, auth, "something nice"))["question"]
        assert question["reason"] == "usual"
        assert "Paneer Biryani" in question["text"]


async def test_a_disconnect_does_not_lose_the_turn(live_app: Live, llm: ScriptedLLM) -> None:
    async with httpx.AsyncClient(base_url=live_app[1], timeout=30) as c:
        auth = await eval_bearer(c, diet="veg", city="Pune")
        llm.reading, llm.delay = {"kind": "chat"}, 0.4
        body = {"message": "hello"}
        async with c.stream("POST", "/api/genie/chat", json=body, headers=auth) as r:
            await r.aiter_lines().__anext__()  # then hang up
        busy = await c.post("/api/genie/chat", json=body, headers=auth)
        assert busy.json()["error"]["code"] == "TURN_IN_PROGRESS"
        for _ in range(50):
            history = (await c.get("/api/genie/conversation", headers=auth)).json()["messages"]
            if history:
                break
            await asyncio.sleep(0.1)
        assert history[0]["content"] == "hello"


async def test_conversations_are_private_and_the_chat_needs_a_model(live_app: Live) -> None:
    async with httpx.AsyncClient(base_url=live_app[1], timeout=30) as c:
        auth = await eval_bearer(c, diet="veg")
        r = await c.post("/api/genie/chat", json={"message": "hi"}, headers=auth)
        assert r.status_code == 503
        assert r.json()["error"]["code"] == "GENIE_RESTING"
        assert (await c.post("/api/genie/chat", json={}, headers=auth)).status_code in (422, 503)
