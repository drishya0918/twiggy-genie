from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from hypothesis import given
from hypothesis import strategies as st

from twiggy_api.memory.profile import OrderLine, TasteProfile, build_profile, taste_score

NOW = datetime(2026, 1, 1, tzinfo=UTC)
LINE = OrderLine(
    order_id=UUID(int=1),
    dish_id="D0001",
    name="Dosa",
    restaurant_id="R001",
    restaurant_name="Cafe",
    cuisine="South Indian",
    spice_level=2,
    quantity=1,
    ordered_at=NOW,
)


def test_recency_and_usual() -> None:
    old = replace(
        LINE,
        order_id=UUID(int=2),
        dish_id="D0002",
        cuisine="North Indian",
        spice_level=5,
        ordered_at=NOW - timedelta(days=30),
    )
    profile = build_profile([old, LINE], now=NOW)
    assert profile.favourite_dishes[0].dish_id == LINE.dish_id
    assert profile.cuisines == pytest.approx({"South Indian": 2 / 3, "North Indian": 1 / 3})
    assert profile.average_spice == pytest.approx(3.0)
    assert profile.usual is None

    repeat = replace(LINE, order_id=old.order_id, ordered_at=old.ordered_at)
    profile = build_profile([repeat, replace(LINE, quantity=3)], now=NOW)
    assert profile.usual is not None
    assert profile.usual.dish_id == LINE.dish_id
    assert profile.usual.quantity == 3
    assert profile.favourite_dishes[0].count == 2


def test_multiple_lines_from_one_order_do_not_make_a_usual() -> None:
    profile = build_profile([LINE, replace(LINE, quantity=3)], now=NOW)
    assert profile.orders == 1
    assert profile.favourite_restaurants[0].count == 1
    assert profile.usual is None


@given(
    st.lists(st.tuples(st.sampled_from(["North Indian", "South Indian"]), st.integers(1, 20))),
    st.sampled_from(["North Indian", "South Indian", "Other"]),
    st.integers(-10, 10),
    st.booleans(),
    st.booleans(),
)
def test_score_bounds_and_cuisine_shares(
    history: list[tuple[str, int]],
    cuisine: str,
    spice: int,
    favourite_dish: bool,
    favourite_restaurant: bool,
) -> None:
    rows = [
        replace(
            LINE,
            order_id=UUID(int=index),
            cuisine=kind,
            quantity=quantity,
            ordered_at=NOW - timedelta(days=index),
        )
        for index, (kind, quantity) in enumerate(history)
    ]
    profile = build_profile(rows, now=NOW)
    dish: dict[str, object] = {
        "dish_id": LINE.dish_id if favourite_dish else "D0002",
        "cuisine": cuisine,
        "spice_level": spice,
    }
    if favourite_restaurant:
        dish["restaurant_id"] = LINE.restaurant_id
    assert 0.0 <= taste_score(profile, dish) <= 0.5
    assert taste_score(TasteProfile(), dish) == 0.0
    if rows:
        assert sum(profile.cuisines.values()) == pytest.approx(1.0)
    else:
        assert profile == TasteProfile()
