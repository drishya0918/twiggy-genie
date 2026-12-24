"""What happened when a case ran, as plain data. The oracle and the report read only this."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ToolLog(BaseModel):
    turn: int
    tool: str
    args: dict[str, Any]
    result: dict[str, Any] | None = None
    error: str = ""


class TurnLog(BaseModel):
    text: str
    reply: str = ""
    events: list[dict[str, Any]] = Field(default_factory=list)
    seconds: float = 0.0
    first_word_seconds: float | None = None

    def of(self, kind: str) -> list[dict[str, Any]]:
        return [e["data"] for e in self.events if e["type"] == kind]


class Transcript(BaseModel):
    case_id: str
    turns: list[TurnLog] = Field(default_factory=list)
    calls: list[ToolLog] = Field(default_factory=list)
    final_cart: dict[str, Any] | None = None
    cost_usd: float = 0.0
    crashed: str = ""
