"""Typed events a turn emits. The SSE route, the replay tests and the evals all consume
these. Prices, allergens and totals reach the UI only through `cart`, `preview` and
`order` events, which carry server data verbatim; model prose never supplies a number."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

EventType = Literal[
    "turn_started",
    "tool_started",
    "tool_finished",
    "token",
    "cart",
    "options",
    "blocked",
    "preview",
    "order",
    "question",
    "error",
    "turn_finished",
]


class Event(BaseModel):
    type: EventType
    data: dict[str, Any] = {}
