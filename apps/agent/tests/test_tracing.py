"""A replayed HTTP turn exercises both the production model adapter and the graph tasks."""

from __future__ import annotations

import json
import uuid
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from conversations import SCRIPTS, cassette
from fastapi import FastAPI
from mcp.server.mcpserver.exceptions import ToolError
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from genie.llm import OpenAICompatible
from genie.parser import ParsedTurn
from genie.quarantine import Summary
from genie.state import ConversationState
from twiggy_api.auth.deps import current_user
from twiggy_api.errors import ApiError
from twiggy_api.genie_api import ledger, router, store
from twiggy_api.mcp_server import context
from twiggy_api.ops import tracing
from twiggy_evals.replay import CachedLLM
from twiggy_evals.shop import Shop


@pytest.fixture
def spans(monkeypatch: pytest.MonkeyPatch) -> InMemorySpanExporter:
    exporter = InMemorySpanExporter()
    provider = TracerProvider(shutdown_on_exit=False)
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(trace, "get_tracer", provider.get_tracer)
    return exporter


def replay_client() -> Mock:
    replay = CachedLLM(cassette())
    usage = SimpleNamespace(prompt_tokens=23, completion_tokens=7, model_extra={"cost": 0.01})

    async def create(**request: Any) -> Any:
        messages = request["messages"]
        if request.get("stream"):
            return chunks(messages)
        if request["response_format"]["json_schema"]["name"] == "Summary":
            answer = await replay.parse("quarantine", messages, Summary)
        else:
            answer = await replay.parse("parse", messages, ParsedTurn)
        choice = SimpleNamespace(message=SimpleNamespace(content=json.dumps(answer)))
        return SimpleNamespace(choices=[choice], usage=usage)

    async def chunks(messages: Any) -> Any:
        async for text in replay.stream("reply", messages):
            choice = SimpleNamespace(delta=SimpleNamespace(content=text))
            yield SimpleNamespace(choices=[choice], usage=None)
        yield SimpleNamespace(choices=[], usage=usage)

    client = Mock()
    client.chat.completions.create = create
    return client


async def test_private_turn(monkeypatch: pytest.MonkeyPatch, spans: InMemorySpanExporter) -> None:
    script = SCRIPTS["exit_check"]
    message = script.says[0]
    address = "12 Private Lane"
    shop = Shop(script.city, script.diet, script.allergens)
    preview = shop.preview_order
    monkeypatch.setattr(shop, "preview_order", lambda: {**preview(), "address": address})
    monkeypatch.setattr(ledger, "check_budget", AsyncMock())
    monkeypatch.setattr(ledger, "record", AsyncMock())
    monkeypatch.setattr(store, "latest", AsyncMock(return_value=(None, ConversationState())))
    monkeypatch.setattr(store, "preferences", AsyncMock(return_value=(lambda _: 0.0, None)))
    monkeypatch.setattr(store, "save", AsyncMock())

    app = FastAPI()
    app.include_router(router.router)
    model = OpenAICompatible(client=replay_client(), model="replay")
    app.dependency_overrides[current_user] = lambda: SimpleNamespace(id=uuid.uuid4())
    app.dependency_overrides[router.get_models] = lambda: lambda _: (model, model)
    connection = AsyncMock()
    connection.__aenter__.return_value = shop
    app.dependency_overrides[router.get_connect] = lambda: lambda _: connection
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        response = await c.post(
            "/api/genie/chat", json={"message": message}, headers={"Authorization": "Bearer test"}
        )
    assert response.status_code == 200
    assert address in response.text
    assert "event: turn_finished" in response.text
    finished = spans.get_finished_spans()
    (root,) = [s for s in finished if s.name == "genie.turn"]
    assert root.parent is None
    assert {s.context.trace_id for s in finished} == {root.context.trace_id}
    assert all(s.parent == root.context for s in finished if s is not root)
    tools = [s.attributes for s in finished if s.name == "genie.tool"]
    assert sorted(attrs["tool"] for attrs in tools) == sorted(name for name, _ in shop.calls)
    assert all(attrs["ok"] and attrs["code"] == "OK" for attrs in tools)
    models = [s.attributes for s in finished if s.name == "genie.llm"]
    assert {"parse", "reply"} <= {attrs["purpose"] for attrs in models}
    for attrs in models:
        assert attrs["model"] == "replay"
        assert (attrs["input_tokens"], attrs["output_tokens"], attrs["cost_usd"]) == (23, 7, 0.01)
    for span in finished:
        assert not span.events
        for private in (message, address, "cf_0", "Bearer test"):
            assert private not in str(dict(span.attributes))


async def test_mcp_refusal_omits_exception_and_arguments(
    monkeypatch: pytest.MonkeyPatch, spans: InMemorySpanExporter
) -> None:
    monkeypatch.setattr(context, "session_factory", Mock())
    monkeypatch.setattr(context, "write_audit_event", AsyncMock())

    @context.tool_errors
    async def place_order(confirmation_id: str) -> None:
        raise ApiError(409, "CART_CHANGED", f"Expired {confirmation_id}")

    with pytest.raises(ToolError):
        await place_order("private-confirmation")
    (span,) = spans.get_finished_spans()
    assert span.name == "mcp.tool"
    assert span.parent is None
    assert dict(span.attributes) == {"tool": "place_order", "ok": False, "code": "CART_CHANGED"}
    assert not span.events
    assert span.status.description is None


def test_no_exporter_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    assert tracing.configure() is None
