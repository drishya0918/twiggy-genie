"""What each Genie turn cost and how long it took, and the caps that depend on it."""

from __future__ import annotations

import logging
import time
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select

from genie.events import Event
from genie.llm import Usage
from twiggy_api.config import get_settings
from twiggy_api.db.models import GenieTurn
from twiggy_api.errors import ApiError
from twiggy_api.mcp_server.context import tool_session as short_session

logger = logging.getLogger(__name__)


class Meter:
    """Adds up one turn's model usage and stamps the totals on its last event."""

    def __init__(self) -> None:
        self._started = time.perf_counter()
        self.usage: list[Usage] = []
        self.first_word_ms: int | None = None
        self.tool_calls = 0

    def add(self, usage: Usage) -> None:
        self.usage.append(usage)

    @property
    def elapsed_ms(self) -> int:
        return round((time.perf_counter() - self._started) * 1000)

    @property
    def cost_micro_usd(self) -> int:
        return round(sum(u.cost_usd for u in self.usage) * 1_000_000)

    def observe(self, event: Event) -> Event:
        if event.type == "token" and self.first_word_ms is None:
            self.first_word_ms = self.elapsed_ms
        if event.type == "turn_finished":
            self.tool_calls = event.data["tool_calls"]
            event.data |= {
                "latency_ms": self.elapsed_ms,
                "model_calls": len(self.usage),
                "cost_micro_usd": self.cost_micro_usd,
            }
        return event


async def record(user_id: uuid.UUID, meter: Meter) -> None:
    """Never lets a bookkeeping failure reach the user."""
    try:
        async with short_session() as session:
            session.add(
                GenieTurn(
                    user_id=user_id,
                    model=meter.usage[0].model if meter.usage else "none",
                    latency_ms=meter.elapsed_ms,
                    first_word_ms=meter.first_word_ms,
                    model_calls=len(meter.usage),
                    tool_calls=meter.tool_calls,
                    input_tokens=sum(u.input_tokens for u in meter.usage),
                    output_tokens=sum(u.output_tokens for u in meter.usage),
                    cost_micro_usd=meter.cost_micro_usd,
                )
            )
    except Exception:
        logger.exception("Could not record a Genie turn")


async def check_budget(user_id: uuid.UUID) -> None:
    """Stop before spending when today's budget is used up, for this user or for everyone."""
    s = get_settings()
    today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    spent = func.coalesce(func.sum(GenieTurn.cost_micro_usd), 0)
    async with short_session() as session:
        everyone = await session.scalar(select(spent).where(GenieTurn.at >= today)) or 0
        mine = (
            await session.scalar(
                select(spent).where(GenieTurn.at >= today, GenieTurn.user_id == user_id)
            )
            or 0
        )
    if mine >= s.genie_user_daily_budget_usd * 1_000_000:
        message = "You've reached today's limit for chatting with Genie."
    elif everyone >= s.genie_daily_budget_usd * 1_000_000:
        message = "Genie has reached today's limit and is resting until tomorrow."
    else:
        return
    raise ApiError(
        429,
        "GENIE_RESTING",
        message,
        hint="Search, menus, the cart and orders still work, in the app and over /mcp.",
    )
