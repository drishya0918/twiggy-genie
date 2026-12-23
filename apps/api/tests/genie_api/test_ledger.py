from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from genie.events import Event
from genie.llm import Usage
from twiggy_api.config import get_settings
from twiggy_api.db.models import GenieTurn, User
from twiggy_api.errors import ApiError
from twiggy_api.genie_api import ledger
from twiggy_api.mcp_server.context import use_session_factory

Db = async_sessionmaker[AsyncSession]


def _meter(cost_usd: float) -> ledger.Meter:
    meter = ledger.Meter()
    usage = {"model": "m", "input_tokens": 100, "output_tokens": 10}
    meter.add(Usage(purpose="parse", cost_usd=cost_usd / 2, **usage))
    meter.add(Usage(purpose="reply", cost_usd=cost_usd / 2, **usage))
    return meter


def test_the_last_event_carries_the_totals() -> None:
    meter = _meter(0.0004)
    meter.observe(Event(type="token", data={"text": "hi"}))
    done = meter.observe(Event(type="turn_finished", data={"tool_calls": 3}))
    assert done.data["cost_micro_usd"] == 400
    assert done.data["model_calls"] == 2
    assert meter.tool_calls == 3
    assert meter.first_word_ms is not None


@pytest.fixture
async def users(db: Db) -> AsyncIterator[list[uuid.UUID]]:
    use_session_factory(db)
    async with db.begin() as s:
        rows = [User(email=f"{i}@example.com", password_hash="x") for i in range(3)]
        s.add_all(rows)
        await s.execute(GenieTurn.__table__.delete())  # type: ignore[attr-defined]
    yield [u.id for u in rows]
    use_session_factory(None)


async def _refused(user_id: uuid.UUID) -> str:
    try:
        await ledger.check_budget(user_id)
    except ApiError as err:
        return err.message if err.code == "GENIE_RESTING" else err.code
    return ""


@pytest.mark.db
async def test_user_cap_then_global_cap(
    users: list[uuid.UUID], db: Db, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "genie_user_daily_budget_usd", 0.01)
    monkeypatch.setattr(get_settings(), "genie_daily_budget_usd", 0.018)
    a, b, c = users
    assert await _refused(a) == ""
    await ledger.record(a, _meter(0.01))
    assert "You've reached" in await _refused(a)
    assert await _refused(b) == ""
    await ledger.record(b, _meter(0.009))
    assert "resting until tomorrow" in await _refused(c)
    async with db() as s:
        row = (await s.scalars(select(GenieTurn).order_by(GenieTurn.id))).first()
    assert row is not None
    assert (row.input_tokens, row.model_calls, row.cost_micro_usd) == (200, 2, 10_000)


@pytest.mark.db
async def test_an_unknown_user_does_not_break_bookkeeping(users: list[uuid.UUID]) -> None:
    await ledger.record(uuid.uuid4(), _meter(0.001))  # logged, not raised
