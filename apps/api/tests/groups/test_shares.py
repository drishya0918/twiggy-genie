from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from twiggy_api.commerce.pricing import price_cart
from twiggy_api.groups.shares import Claim, allot, split_bill

YOU, ASHA, RAVI = Claim("You", "D1"), Claim("Asha", "D2"), Claim("Ravi", "D2")


def test_everyone_pays_for_their_own_dish_and_fees_follow_the_food() -> None:
    you, asha, ravi = split_bill([YOU, ASHA, RAVI], [("D1", 1, 200), ("D2", 2, 100)], 44_000)
    assert (you.items_paise, asha.items_paise, ravi.items_paise) == (20_000, 10_000, 10_000)
    assert (you.fees_and_taxes_paise, asha.fees_and_taxes_paise) == (2_000, 1_000)


def test_extras_the_host_adds_are_shared_equally() -> None:
    lines = [("D1", 1, 200), ("D2", 1, 100), ("D9", 1, 50)]
    you, asha = split_bill([YOU, ASHA], lines, 35_000)
    assert (you.items_paise, asha.items_paise) == (22_500, 12_500)


def test_a_dish_taken_out_of_the_cart_is_not_charged() -> None:
    you, asha = split_bill([YOU, ASHA], [("D1", 1, 200)], 21_000)
    assert (you.total_paise, asha.total_paise) == (21_000, 0)


def test_someone_who_joined_after_the_choosing_owes_nothing() -> None:
    late = Claim("Meera", None)
    shares = split_bill([YOU, late], [("D1", 1, 200), ("D9", 1, 51)], 26_000)
    assert shares[1].total_paise == 0
    assert split_bill([Claim("You", None)], [("D1", 1, 200)], 21_000) == []


def test_odd_paise_are_never_lost() -> None:
    assert allot(100, [1, 1, 1]) == [34, 33, 33]
    assert allot(0, [5, 1]) == [0, 0]
    assert allot(7, []) == []


people = st.lists(st.sampled_from(["D1", "D2", "D3", None]), min_size=1, max_size=10)
carts = st.dictionaries(
    st.sampled_from(["D1", "D2", "D3", "D4"]),
    st.tuples(st.integers(1, 20), st.integers(1, 999)),
    min_size=1,
)


@given(people, carts, st.floats(0, 30))
def test_shares_always_add_up_to_the_exact_total(
    dishes: list[str | None], cart: dict[str, tuple[int, int]], km: float
) -> None:
    lines = [(dish, quantity, unit) for dish, (quantity, unit) in cart.items()]
    total = price_cart([(unit, quantity) for _, quantity, unit in lines], distance_km=km)
    claims = [Claim(f"P{i}", dish) for i, dish in enumerate(dishes)]
    shares = split_bill(claims, lines, total.total_paise)
    if any(dishes):
        assert sum(s.total_paise for s in shares) == total.total_paise
        assert all(s.items_paise >= 0 and s.fees_and_taxes_paise >= 0 for s in shares)
    else:
        assert shares == []
