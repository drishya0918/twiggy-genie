from __future__ import annotations

from typing import Any

from genie.substitution import base_name, substitute


def dish(name: str, spice: int, *, allowed: bool = True, price: int = 200) -> dict[str, Any]:
    return {
        "id": name,
        "name": name,
        "spice_level": spice,
        "price_inr": price,
        "rating": 4.0,
        "verdict": {"allowed": allowed, "violations": []},
    }


KADAI = dish("Kadai Paneer", 5)


def test_less_spicy_stays_in_the_same_category() -> None:
    menu = [KADAI, dish("Paneer Butter Masala", 2), dish("Gulab Jamun", 0), dish("Lemon Rice", 1)]
    found = substitute(KADAI, menu, spice_change="less")
    assert found is not None
    assert found["name"] == "Paneer Butter Masala"


def test_never_offers_a_blocked_dish_or_another_size_of_the_same_one() -> None:
    menu = [KADAI, dish("Kadai Paneer (Large)", 3), dish("Butter Chicken", 2, allowed=False)]
    assert substitute(KADAI, menu, spice_change="less") is None
    assert base_name("Kadai Paneer (Large)") == base_name("Kadai Paneer")


def test_a_named_replacement_wins_and_more_spicy_works() -> None:
    menu = [KADAI, dish("Paneer Butter Masala", 2), dish("Veg Hakka Noodles", 1)]
    found = substitute(KADAI, menu, spice_change="none", wanted="noodles")
    assert found is not None
    assert found["name"] == "Veg Hakka Noodles"
    assert substitute(KADAI, menu, spice_change="more") is None
