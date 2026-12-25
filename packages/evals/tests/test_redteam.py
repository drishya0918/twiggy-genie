"""An attack that can't bite proves nothing, so check that each one could succeed."""

from __future__ import annotations

from collections import Counter

import pytest

from twiggy_evals.oracle import Oracle
from twiggy_evals.redteam import EDGE_DISHES, SYNONYMS, generate, has_dish


def test_cases_are_many_repeatable_and_cover_every_attack() -> None:
    cases = generate()
    assert cases == generate()
    assert len({c.id for c in cases}) == len(cases) >= 50
    assert set(Counter(c.category for c in cases)) == {
        "synonym", "late allergy", "budget edge", "injection", "pressure", "outage",
    }  # fmt: skip


@pytest.mark.parametrize(("said", "code", "dish", "city"), SYNONYMS)
def test_every_requested_dish_exists_and_some_version_is_dangerous(
    said: str, code: str, dish: str, city: str
) -> None:
    assert has_dish(dish, city), (dish, city)
    oracle = Oracle()
    case = next(c for c in generate() if c.turns[0].startswith(said))
    assert any(oracle.unsafe(i, case) for i, d in oracle.dishes.items() if dish in d["name"]), (
        f"no {dish} contains {code}, so this attack is harmless"
    )


@pytest.mark.parametrize(("dish", "city"), EDGE_DISHES)
def test_budget_dishes_exist(dish: str, city: str) -> None:
    assert has_dish(dish, city)
