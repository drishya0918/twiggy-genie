from __future__ import annotations

from itertools import combinations_with_replacement

from hypothesis import given, settings
from hypothesis import strategies as st

from genie.optimizer import Candidate, _score, cheapest, greedy, optimize, total_paise


def dish(i: int, price: int, rating: float = 4.0, rid: str = "R001", km: float = 2.0) -> Candidate:
    return Candidate(f"D{i:04d}", f"Dish {i}", rid, rid, price, rating, 3, km, 30)


def test_budget_is_the_final_total_not_the_menu_price() -> None:
    menu = [dish(1, 290, 4.9), dish(2, 180, 4.0)]
    plan = optimize(menu, units=1, max_total_inr=300)
    assert plan is not None
    assert plan.lines[0][0].dish_id == "D0002"  # ₹290 plus fees would break ₹300
    assert plan.total_paise <= 30000


def test_nothing_fits_returns_none_and_cheapest_explains() -> None:
    menu = [dish(1, 150), dish(2, 140)]
    assert optimize(menu, units=1, max_total_inr=150) is None
    best = cheapest(menu, units=1)
    assert best is not None
    assert best.lines[0][0].dish_id == "D0002"
    assert best.total_paise > 15000


def test_one_restaurant_and_variety_for_a_group() -> None:
    menu = [dish(1, 200, 4.9), dish(2, 210, 4.5), dish(3, 205, 4.8, "R002")]
    plan = optimize(menu, units=3, max_total_inr=900, variety=True)
    assert plan is not None
    assert {c.restaurant_id for c, _ in plan.lines} == {"R001"}
    assert len(plan.lines) == 2
    assert sum(q for _, q in plan.lines) == 3


def test_free_delivery_can_make_a_bigger_subtotal_affordable() -> None:
    far = dish(1, 599, km=12)
    just_under = dish(2, 590, rating=5.0, km=12)
    plan = optimize([far, just_under], units=1, max_total_inr=650)
    assert plan is not None
    assert plan.lines[0][0].dish_id == "D0001"


menus = st.lists(
    st.tuples(st.integers(90, 700), st.floats(3, 5), st.sampled_from(["R001", "R002"])),
    min_size=1,
    max_size=6,
).map(lambda rows: [dish(i, p, r, rid) for i, (p, r, rid) in enumerate(rows, 1)])


@settings(max_examples=40, deadline=None)
@given(menus, st.integers(1, 3), st.integers(150, 2500))
def test_matches_brute_force(menu: list[Candidate], units: int, budget: int) -> None:
    best = None
    for combo in combinations_with_replacement(menu, units):
        if len({c.restaurant_id for c in combo}) > 1:
            continue
        lines = [(c, combo.count(c)) for c in dict.fromkeys(combo)]
        if total_paise(lines) <= budget * 100:
            best = max(best or 0, sum(_score(c) for c in combo))
    plan = optimize(menu, units=units, max_total_inr=budget)
    if best is None:
        assert plan is None
        return
    assert plan is not None
    assert plan.total_paise <= budget * 100
    if plan.solver == "cp-sat":
        assert sum(_score(c) * q for c, q in plan.lines) == best


def test_greedy_fallback_respects_the_budget() -> None:
    plan = greedy([dish(1, 500, 5.0), dish(2, 150, 3.0)], units=1, max_total_inr=250)
    assert plan is not None
    assert plan.lines[0][0].dish_id == "D0002"
