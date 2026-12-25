from __future__ import annotations

from datetime import datetime

import pytest

from genie.times import IST, spoken, stated_time, wants_it_now

NOW = datetime(2026, 12, 25, 10, 0, tzinfo=IST)  # a Friday, ten in the morning


def _at(message: str, now: datetime = NOW) -> str | None:
    found = stated_time(message, now)
    return f"{found.at:%d %H:%M}" if found else None


@pytest.mark.parametrize(
    ("said", "at"),
    [
        ("butter chicken at 8", "25 20:00"),
        ("dinner for two at 8pm", "25 20:00"),
        ("biryani at 1:30 pm tomorrow", "26 13:30"),
        ("schedule it for 7.30 pm", "25 19:30"),
        ("lunch at 1", "25 13:00"),
        ("breakfast tomorrow at 9", "26 09:00"),
        ("raat 8 baje biryani bhej dena", "25 20:00"),
        ("kal dopahar 1 baje", "26 13:00"),
        ("subah 9 baje idli", "26 09:00"),
        ("रात 8 बजे बिरयानी", "25 20:00"),
        ("कल दोपहर १ बजे", "26 13:00"),
        ("at 21:15", "25 21:15"),
        ("in 2 hours", "25 12:00"),
        ("2 ghante baad bhejna", "25 12:00"),
        ("dinner at 12 tonight", "26 00:00"),
        ("at 11", "25 11:00"),
        ("today at 9", "25 21:00"),
    ],
)
def test_times_people_say(said: str, at: str) -> None:
    assert _at(said) == at


@pytest.mark.parametrize(
    "said",
    ["paneer under 300", "dinner for 8", "something spicy tonight", "make it 8", "10 biryanis",
     "arrives in 30 minutes", "at 300 rupees", "rated at 4 stars", "deliver in 2 hours",
     "today at 9 am", "at 25", "yes", ""],
)  # fmt: skip
def test_other_numbers_are_not_times(said: str) -> None:
    assert _at(said) is None


def test_the_next_eight_oclock_depends_on_the_clock() -> None:
    assert _at("at 8", datetime(2026, 12, 25, 21, 0, tzinfo=IST)) == "26 08:00"
    assert _at("at 8", datetime(2026, 12, 25, 19, 59, tzinfo=IST)) == "26 08:00"
    assert _at("at 8 pm", datetime(2026, 12, 25, 21, 0, tzinfo=IST)) == "26 20:00"


def test_a_new_hour_keeps_the_day_already_chosen() -> None:
    tomorrow_night = datetime(2026, 12, 26, 20, 0, tzinfo=IST)
    for said, at in (
        ("make it at 9", "26 21:00"),
        ("at 1pm", "26 13:00"),
        ("today at 9", "25 21:00"),
    ):
        found = stated_time(said, NOW, near=tomorrow_night)
        assert found is not None
        assert f"{found.at:%d %H:%M}" == at


@pytest.mark.parametrize(
    ("said", "rest"),
    [
        ("make it at 8", "make it"),
        ("dinner for two under 900 at 8 pm", "dinner for two under 900"),
        ("Raat 8 baje butter chicken", "butter chicken"),
        ("schedule it for tomorrow at 1pm", "for"),
    ],
)
def test_the_model_never_sees_the_time(said: str, rest: str) -> None:
    found = stated_time(said, NOW)
    assert found is not None
    assert found.rest == rest


def test_wording() -> None:
    assert spoken(datetime(2026, 12, 25, 20, 0, tzinfo=IST), NOW) == "8:00 pm today"
    assert spoken(datetime(2026, 12, 26, 0, 5, tzinfo=IST), NOW) == "12:05 am tomorrow"
    assert spoken(datetime(2026, 12, 28, 13, 0, tzinfo=IST), NOW) == "1:00 pm on Monday"
    assert wants_it_now("actually, now instead")
    assert not wants_it_now("what is open now")
