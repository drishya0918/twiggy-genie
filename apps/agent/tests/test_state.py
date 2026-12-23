from __future__ import annotations

from datetime import UTC, datetime

from genie.state import MAX_MESSAGES, ConversationState, PendingConfirmation


def test_state_round_trips_through_json() -> None:
    state = ConversationState(
        pending=PendingConfirmation(
            confirmation_id="cf_x",
            total_paise=30000,
            expires_at=datetime(2026, 12, 23, tzinfo=UTC),
            step_up_required=False,
        )
    )
    state.remember("user", "make it two")
    state.learn_ids({"D0001", "R001"})
    assert ConversationState.model_validate_json(state.model_dump_json()) == state


def test_history_is_bounded_and_ids_are_unique() -> None:
    state = ConversationState()
    for i in range(40):
        state.remember("user", str(i))
        state.learn_ids({"D0001"})
    assert len(state.messages) == MAX_MESSAGES
    assert state.messages[-1].content == "39"
    assert state.known_ids == ["D0001"]
