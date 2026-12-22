from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from twiggy_api.db.models import OrderStatus as S
from twiggy_api.errors import ApiError
from twiggy_api.orders.state import TRANSITIONS, check_transition, due_transitions

T0 = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)


def _due(current: S, minutes: float, speed: float = 1.0) -> list[S]:
    now = T0 + timedelta(minutes=minutes)
    due = due_transitions(current, placed_at=T0, p50_minutes=30, speed=speed, now=now)
    return [s for s, _ in due]


def test_timeline_and_catch_up() -> None:
    assert _due(S.PLACED, 1) == []
    assert _due(S.PLACED, 3) == [S.ACCEPTED]
    assert _due(S.PLACED, 30) == [S.ACCEPTED, S.PREPARING, S.OUT_FOR_DELIVERY, S.DELIVERED]
    assert _due(S.PREPARING, 30) == [S.OUT_FOR_DELIVERY, S.DELIVERED]
    assert _due(S.PLACED, 3, speed=10) == _due(S.PLACED, 30)


def test_terminal_states_never_move() -> None:
    assert _due(S.CANCELLED, 10_000) == []
    assert _due(S.DELIVERED, 10_000) == []


@pytest.mark.parametrize("status", [S.PREPARING, S.OUT_FOR_DELIVERY, S.DELIVERED, S.CANCELLED])
def test_cancel_only_before_preparing(status: S) -> None:
    check_transition(S.PLACED, S.CANCELLED)
    check_transition(S.ACCEPTED, S.CANCELLED)
    with pytest.raises(ApiError) as e:
        check_transition(status, S.CANCELLED)
    assert e.value.code == "CANNOT_CANCEL"


def test_illegal_jump_raises() -> None:
    with pytest.raises(ApiError) as e:
        check_transition(S.PLACED, S.DELIVERED)
    assert e.value.code == "ILLEGAL_TRANSITION"


@given(st.sampled_from(list(S)), st.floats(0, 5000), st.floats(0.1, 100))
def test_simulator_only_makes_legal_moves(current: S, minutes: float, speed: float) -> None:
    for status in _due(current, minutes, speed):
        assert status in TRANSITIONS[current]
        current = status
