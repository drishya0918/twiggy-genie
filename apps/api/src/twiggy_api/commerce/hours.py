"""Evaluate restaurant opening hours in Asia/Kolkata."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict

IST = ZoneInfo("Asia/Kolkata")
_WINDOW_PATTERN = re.compile(r"\s*([0-9]{2}:[0-9]{2})\s*-\s*([0-9]{2}:[0-9]{2})\s*")


@dataclass(frozen=True)
class Window:
    opens_at: time
    closes_at: time
    weekday: int | None = None

    @property
    def overnight(self) -> bool:
        return not (self.opens_at == self.closes_at == time.min) and self.closes_at <= self.opens_at


class OpenStatus(BaseModel):
    model_config = ConfigDict(frozen=True)

    is_open: bool
    reason: Literal["open", "closed_by_operator", "outside_hours"]
    next_opens_at: datetime | None


def parse_open_hours(raw: str) -> list[Window]:
    """Parse comma-separated HH:MM-HH:MM windows."""
    windows = []
    for part in raw.split(","):
        match = _WINDOW_PATTERN.fullmatch(part)
        if match is None:
            raise ValueError(f"Invalid opening-hours window {part!r}: expected HH:MM-HH:MM")
        try:
            opens_at = time.fromisoformat(match[1])
            closes_at = time.fromisoformat(match[2])
        except ValueError as exc:
            raise ValueError(f"Invalid clock time in opening-hours window {part!r}") from exc
        windows.append(Window(opens_at, closes_at))
    return windows


def _as_ist(when: datetime) -> datetime:
    if when.utcoffset() is None:
        raise ValueError("when must be timezone-aware")
    return when.astimezone(IST)


def _is_open_local(windows: Sequence[Window], local: datetime) -> bool:
    weekday, clock = local.weekday(), local.time()
    for window in windows:
        if window.weekday is None or window.weekday == weekday:
            if window.opens_at == window.closes_at == time.min:
                return True
            if window.opens_at <= clock and (window.overnight or clock < window.closes_at):
                return True
        if (
            window.overnight
            and clock < window.closes_at
            and (window.weekday is None or window.weekday == (weekday - 1) % 7)
        ):
            return True
    return False


def is_open_at(windows: Sequence[Window], when: datetime) -> bool:
    """Check opening hours at a timezone-aware instant."""
    return _is_open_local(windows, _as_ist(when))


def restaurant_status(
    *,
    operator_open: bool,
    windows: Sequence[Window],
    when: datetime,
    ignore_hours: bool = False,
) -> OpenStatus:
    """Report availability and, when outside hours, the next opening in IST.

    `ignore_hours` is set only for test users from POST /api/eval/token, so automated tests
    can order at any time of day. The operator's closed flag always wins."""
    local = _as_ist(when)
    if not operator_open:
        return OpenStatus(is_open=False, reason="closed_by_operator", next_opens_at=None)
    if ignore_hours or _is_open_local(windows, local):
        return OpenStatus(is_open=True, reason="open", next_opens_at=None)

    deadline = local + timedelta(days=7)
    for offset in range(8):
        day = local.date() + timedelta(days=offset)
        openings = (
            datetime.combine(day, window.opens_at, tzinfo=IST)
            for window in windows
            if window.weekday is None or window.weekday == day.weekday()
        )
        next_open = min(
            (opening for opening in openings if local < opening <= deadline), default=None
        )
        if next_open is not None:
            return OpenStatus(is_open=False, reason="outside_hours", next_opens_at=next_open)
    return OpenStatus(is_open=False, reason="outside_hours", next_opens_at=None)
