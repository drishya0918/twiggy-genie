from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from genie import mcp_client
from genie.events import Event
from genie.gate import pass_gate
from genie.mcp_client import MAX_CALLS_PER_TURN, ToolCallError, Tools
from genie.state import ConversationState, PendingConfirmation


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mcp_client, "RETRY_DELAYS", (0.0, 0.0))


class Flaky:
    def __init__(self, *failures: Exception) -> None:
        self.failures, self.calls = list(failures), 0

    async def __call__(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        self.calls += 1
        if self.failures:
            raise self.failures.pop(0)
        return {"restaurants": [], "total_matches": 0, "blocked_matches": []}


def _refusal(code: str) -> ToolCallError:
    return ToolCallError("x", {"code": code, "message": "No."})


async def test_a_brief_outage_is_invisible_and_shows_as_one_step() -> None:
    server = Flaky(ConnectionError(), _refusal("RATE_LIMITED"))
    events: list[Event] = []
    await Tools(server, events.append)("search_restaurants")
    assert server.calls == 3
    assert [e.type for e in events] == ["tool_started", "tool_finished"]


async def test_retries_are_bounded_and_end_in_a_clear_message() -> None:
    server = Flaky(*[ConnectionError()] * 10)
    with pytest.raises(ToolCallError) as e:
        await Tools(server, lambda _: None)("search_restaurants")
    assert (server.calls, e.value.code) == (3, "UNAVAILABLE")
    assert "try again" in e.value.message


async def test_refusals_and_writes_are_never_retried() -> None:
    refused, write = Flaky(_refusal("RESTAURANT_CLOSED")), Flaky(ConnectionError())
    with pytest.raises(ToolCallError):
        await Tools(refused, lambda _: None)("get_menu", restaurant_id="R001")
    with pytest.raises(ToolCallError):
        await Tools(write, lambda _: None)("add_to_cart", dish_id="D0001")
    assert (refused.calls, write.calls) == (1, 1)


async def test_a_lost_place_order_is_reported_as_unclear_not_as_failed() -> None:
    now = datetime(2026, 12, 24, tzinfo=UTC)
    pending = PendingConfirmation(
        confirmation_id="cf_1",
        total_paise=100,
        expires_at=now + timedelta(minutes=5),
        step_up_required=False,
    )
    server = Flaky(ConnectionError())
    state = ConversationState(pending=pending)
    result = await pass_gate("yes", state, Tools(server, lambda _: None), now=now)
    assert (result.outcome, server.calls) == ("unclear", 1)
    assert "check your orders" in result.message


async def test_a_runaway_turn_is_stopped() -> None:
    tools = Tools(Flaky(), lambda _: None)
    for _ in range(MAX_CALLS_PER_TURN):
        await tools("search_restaurants")
    with pytest.raises(ToolCallError, match="too many steps"):
        await tools("search_restaurants")
