"""Order state machine and time-derived simulator. Pure: no I/O and no clock.

Status is a function of elapsed time since placement, so it needs no background worker,
survives restarts, and catches up correctly after downtime.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Final

from twiggy_api.db.models import OrderStatus as S
from twiggy_api.errors import ApiError

TRANSITIONS: Final[dict[S, frozenset[S]]] = {
    S.SCHEDULED: frozenset({S.PLACED, S.CANCELLED}),
    S.PLACED: frozenset({S.ACCEPTED, S.CANCELLED}),
    S.ACCEPTED: frozenset({S.PREPARING, S.CANCELLED}),
    S.PREPARING: frozenset({S.OUT_FOR_DELIVERY}),
    S.OUT_FOR_DELIVERY: frozenset({S.DELIVERED}),
    S.DELIVERED: frozenset(),
    S.CANCELLED: frozenset(),
}
# When each status is reached, as a fraction of the P50 ETA.
TIMELINE: Final[tuple[tuple[S, float], ...]] = (
    (S.ACCEPTED, 0.10),
    (S.PREPARING, 0.30),
    (S.OUT_FOR_DELIVERY, 0.60),
    (S.DELIVERED, 1.0),
)


def check_transition(current: S, new: S) -> None:
    if new in TRANSITIONS[current]:
        return
    if new is S.CANCELLED:
        raise ApiError(
            409,
            "CANNOT_CANCEL",
            f"This order is {current.value} and can no longer be cancelled.",
            hint="Orders can be cancelled only before the kitchen starts PREPARING.",
            details={"status": current.value},
        )
    raise ApiError(
        409, "ILLEGAL_TRANSITION", f"An order can't go from {current.value} to {new.value}."
    )


def due_transitions(
    current: S, *, placed_at: datetime, p50_minutes: int, speed: float, now: datetime
) -> list[tuple[S, datetime]]:
    """Transitions that should have happened by `now`, in order, with their exact times."""
    out: list[tuple[S, datetime]] = []
    for status, fraction in TIMELINE:
        at = placed_at + timedelta(minutes=p50_minutes * fraction / speed)
        if at > now:
            break
        if status in TRANSITIONS[current]:
            out.append((status, at))
            current = status
    return out
