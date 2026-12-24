"""Genie's only way to act: the same eight MCP tools any outside client gets.

The adapter wraps the official SDK client, emits an event around each call for the UI's
tool trace, records the ids each result contained (the capability firewall relies on it),
and keeps untrusted restaurant text away from the planner.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any, Protocol

import httpx2
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client
from opentelemetry import trace
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

from genie.events import Event
from genie.firewall import Firewall

Emit = Callable[[Event], None]
_ID = re.compile(r"^(?:[RD]\d{3,4}|[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12})$")
_ID_KEYS = ("id", "dish_id", "restaurant_id", "order_id")
_HIDDEN_ARGS = ("confirmation_id",)
# Safe to repeat: reading changes nothing, and a preview only issues a fresh confirmation.
_REPEATABLE = frozenset(
    {"search_restaurants", "get_menu", "view_cart", "preview_order", "track_order"}
)
_TRANSIENT = frozenset({"UNAVAILABLE", "RATE_LIMITED"})
RETRY_DELAYS = (0.3, 0.9)
MAX_CALLS_PER_TURN = 15


class ToolCallError(Exception):
    """A tool refused. Carries the server's code, message and recovery hint."""

    def __init__(self, tool: str, error: dict[str, Any], status: int = 0) -> None:
        super().__init__(error.get("message", "Tool failed"))
        self.tool = tool
        self.code: str = error.get("code", "TOOL_ERROR")
        self.message: str = error.get("message", "Something went wrong.")
        self.hint: str = error.get("hint", "")
        self.details: dict[str, Any] = error.get("details", {})
        self.status = status


class RawCaller(Protocol):
    async def __call__(self, tool: str, args: dict[str, Any]) -> dict[str, Any]: ...


def collect_ids(value: object) -> set[str]:
    """Every restaurant, dish and order id in a tool result."""
    found: set[str] = set()
    if isinstance(value, dict):
        for key, inner in value.items():
            if key in _ID_KEYS and isinstance(inner, str) and _ID.match(inner):
                found.add(inner)
            else:
                found |= collect_ids(inner)
    elif isinstance(value, list):
        for inner in value:
            found |= collect_ids(inner)
    return found


def strip_untrusted(value: Any) -> Any:
    """Drop the text of untrusted envelopes, keeping the source and injection flags."""
    if isinstance(value, dict):
        if value.get("kind") == "untrusted_text":
            return {"kind": "untrusted_text", "source": value["source"], "flags": value["flags"]}
        return {k: strip_untrusted(v) for k, v in value.items()}
    if isinstance(value, list):
        return [strip_untrusted(v) for v in value]
    return value


def find_untrusted(value: Any) -> dict[str, tuple[str, list[str]]]:
    """Untrusted envelopes by source: (text, flags)."""
    if isinstance(value, dict):
        if value.get("kind") == "untrusted_text":
            return {value["source"]: (value["text"], value["flags"])}
        value = list(value.values())
    found: dict[str, tuple[str, list[str]]] = {}
    if isinstance(value, list):
        for inner in value:
            found |= find_untrusted(inner)
    return found


def _brief(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    """A small result summary for the trace. Full data goes out in dedicated events."""
    match tool:
        case "search_restaurants":
            return {
                "restaurants": [r["name"] for r in result["restaurants"][:5]],
                "total_matches": result["total_matches"],
                "blocked": len(result["blocked_matches"]),
            }
        case "get_menu":
            return {
                "restaurant": result["name"],
                "dishes": len(result["dishes"]),
                "blocked": result["blocked_count"],
            }
        case "add_to_cart" | "view_cart":
            return {
                "items": result["item_count"],
                "total_paise": result["pricing"]["total_paise"],
            }
        case "preview_order":
            return {
                "total": result["total_display"],
                "eta_p50_minutes": result["eta"]["p50_minutes"],
                "step_up_required": result["step_up_required"],
            }
        case _:
            return {k: result[k] for k in ("order_id", "status") if k in result}


class Tools:
    def __init__(self, call: RawCaller, emit: Emit, firewall: Firewall | None = None) -> None:
        self._call = call
        self._emit = emit
        self.firewall = firewall or Firewall(set(), "")
        self._enforce = firewall is not None
        self.seen_ids: set[str] = set()
        self.count = 0
        # Held apart from results. Only the quarantine model may be given these.
        self.untrusted: dict[str, tuple[str, list[str]]] = {}

    async def _with_retries(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        """Try again only when it can help and can't do harm. A refusal is never retried."""
        delays = [*RETRY_DELAYS] if tool in _REPEATABLE else []
        while True:
            try:
                return await self._call(tool, args)
            except ToolCallError as failure:
                error = failure
            except Exception as exc:
                message = "The kitchen isn't answering right now. Please try again in a moment."
                error = ToolCallError(tool, {"code": "UNAVAILABLE", "message": message})
                error.__cause__ = exc
            if error.code not in _TRANSIENT or not delays:
                raise error
            await asyncio.sleep(delays.pop(0))

    async def __call__(self, tool: str, **args: Any) -> dict[str, Any]:
        args = {k: v for k, v in args.items() if v is not None}
        if self._enforce:
            self.firewall.check(tool, args)
        if self.count >= MAX_CALLS_PER_TURN:
            message = "That took too many steps. Try asking for one thing at a time."
            raise ToolCallError(tool, {"code": "TOO_MANY_STEPS", "message": message})
        self.count += 1
        call_id = self.count
        shown = {k: ("hidden" if k in _HIDDEN_ARGS else v) for k, v in args.items()}
        self._emit(Event(type="tool_started", data={"id": call_id, "tool": tool, "args": shown}))
        started = time.perf_counter()

        def finish(ok: bool, **data: Any) -> None:
            ms = round((time.perf_counter() - started) * 1000)
            body = {"id": call_id, "tool": tool, "ok": ok, "duration_ms": ms, **data}
            self._emit(Event(type="tool_finished", data=body))

        span = trace.get_tracer(__name__).start_span("genie.tool")
        code = "ERROR"
        try:
            raw = await self._with_retries(tool, args)
            self.untrusted |= find_untrusted(raw)
            result = strip_untrusted(raw)
            code = "OK"
        except ToolCallError as failure:
            code = failure.code
            finish(False, code=failure.code, message=failure.message)
            raise
        finally:
            span.set_attributes({"tool": tool, "ok": code == "OK", "code": code})
            span.end()
        new_ids = collect_ids(result)
        self.seen_ids |= new_ids
        self.firewall.learn(new_ids)
        finish(True, result=_brief(tool, result))
        return dict(result)


@asynccontextmanager
async def mcp_caller(url: str, bearer: str) -> AsyncIterator[RawCaller]:
    """Connect to an MCP endpoint as one user. The token is the user's own, so Genie has
    exactly the rights that user has and no others."""
    headers = {"Authorization": f"Bearer {bearer}"}
    TraceContextTextMapPropagator().inject(headers)
    async with (
        httpx2.AsyncClient(headers=headers, timeout=15) as http,
        Client(streamable_http_client(url, http_client=http)) as client,
    ):

        async def call(tool: str, args: dict[str, Any]) -> dict[str, Any]:
            result = await client.call_tool(tool, args)
            if result.is_error:
                text = "".join(getattr(part, "text", "") for part in result.content)
                raise parse_failure(tool, text)
            return dict(result.structured_content or {})

        yield call


def parse_failure(tool: str, text: str) -> ToolCallError:
    try:
        body = json.loads(text[text.index("{") :])
        return ToolCallError(tool, body["error"], body.get("status", 0))
    except (ValueError, KeyError, TypeError):
        # The SDK's own argument validation, or a crash: no structured body.
        return ToolCallError(
            tool, {"code": "INVALID_ARGUMENTS", "message": "The call was invalid."}
        )
