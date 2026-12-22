from datetime import UTC, datetime, time

import pytest

from twiggy_api.commerce.hours import IST, Window, is_open_at, parse_open_hours, restaurant_status


@pytest.mark.parametrize(
    ("raw", "hour", "minute", "expected"),
    [
        ("10:00-23:00", 9, 59, False),
        ("10:00-23:00", 10, 0, True),
        ("10:00-23:00", 23, 0, False),
        ("18:00-02:00", 1, 59, True),
        ("18:00-02:00", 2, 0, False),
        ("18:00-02:00", 17, 59, False),
        ("18:00-02:00", 18, 0, True),
        ("00:00-00:00", 0, 0, True),
        ("00:00-00:00", 23, 59, True),
    ],
)
def test_opening_hours(raw: str, hour: int, minute: int, expected: bool) -> None:
    assert (
        is_open_at(parse_open_hours(raw), datetime(2026, 12, 21, hour, minute, tzinfo=IST))
        is expected
    )


def test_weekday_overnight_window_belongs_to_opening_day() -> None:
    monday = Window(time(18), time(2), weekday=0)
    assert monday.overnight
    assert not is_open_at([monday], datetime(2026, 12, 21, 1, tzinfo=IST))
    assert is_open_at([monday], datetime(2026, 12, 22, 1, tzinfo=IST))
    assert not is_open_at([monday], datetime(2026, 12, 22, 2, tzinfo=IST))


def test_midnight_window_on_specific_weekday() -> None:
    monday = Window(time.min, time.min, weekday=0)
    assert not monday.overnight
    assert is_open_at([monday], datetime(2026, 12, 21, 23, 59, tzinfo=IST))
    assert not is_open_at([monday], datetime(2026, 12, 22, 0, tzinfo=IST))


def test_utc_input_is_converted_to_ist() -> None:
    assert is_open_at(parse_open_hours("10:00-23:00"), datetime(2026, 12, 21, 4, 30, tzinfo=UTC))


def test_naive_datetime_raises() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        is_open_at(parse_open_hours("10:00-23:00"), datetime(2026, 12, 21, 12))


def test_operator_closed_wins() -> None:
    status = restaurant_status(
        operator_open=False,
        windows=parse_open_hours("10:00-23:00"),
        when=datetime(2026, 12, 21, 12, tzinfo=IST),
    )
    assert not status.is_open
    assert status.reason == "closed_by_operator"
    assert status.next_opens_at is None


def test_next_opening_in_ist() -> None:
    status = restaurant_status(
        operator_open=True,
        windows=parse_open_hours("19:00-23:00, 10:00-15:00"),
        when=datetime(2026, 12, 21, 2, 30, tzinfo=UTC),
    )
    assert not status.is_open
    assert status.reason == "outside_hours"
    assert status.next_opens_at == datetime(2026, 12, 21, 10, tzinfo=IST)
    assert status.next_opens_at.tzinfo is IST


def test_next_weekly_opening() -> None:
    status = restaurant_status(
        operator_open=True,
        windows=[Window(time(10), time(23), weekday=0)],
        when=datetime(2026, 12, 21, 23, tzinfo=IST),
    )
    assert status.next_opens_at == datetime(2026, 12, 28, 10, tzinfo=IST)


def test_open_restaurant_status() -> None:
    status = restaurant_status(
        operator_open=True,
        windows=parse_open_hours("10:00-23:00"),
        when=datetime(2026, 12, 21, 12, tzinfo=IST),
    )
    assert status.is_open
    assert status.reason == "open"
    assert status.next_opens_at is None


@pytest.mark.parametrize("raw", ["", "10-23", "24:00-01:00", "10:60-23:00", "10:00-23:00,"])
def test_malformed_hours(raw: str) -> None:
    with pytest.raises(ValueError, match="opening-hours window"):
        parse_open_hours(raw)


def test_parse_multiple_windows() -> None:
    assert parse_open_hours(" 11:00 - 15:00 , 19:00-23:00 ") == [
        Window(time(11), time(15)),
        Window(time(19), time(23)),
    ]
