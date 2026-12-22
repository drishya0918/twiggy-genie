from hypothesis import given
from hypothesis import strategies as st

from twiggy_api.commerce.pricing import price_cart


def test_worked_example() -> None:
    result = price_cart([(149, 2), (51, 1)], distance_km=3.2)
    assert result.items_subtotal_paise == 34_900
    assert [line.amount_paise for line in result.lines] == [34_900, 1500, 2900, 500, 1820, 612]
    assert result.fees_paise == 4900
    assert result.taxes_paise == 2432
    assert result.total_paise == 42_232
    assert result.as_rupees_display()["items_subtotal"] == "₹349.00"


def test_empty_cart() -> None:
    result = price_cart([], distance_km=20)
    assert not result.lines
    assert result.items_subtotal_paise == result.fees_paise == result.taxes_paise == 0
    assert result.total_paise == 0


def test_free_delivery_boundary_and_delivery_cap() -> None:
    below = price_cart([(1, 598)], distance_km=20)
    at = price_cart([(1, 599)], distance_km=20)
    delivery = next(line for line in below.lines if line.code == "delivery")
    free = next(line for line in at.lines if line.code == "delivery")
    assert delivery.amount_paise == 9000
    assert free.amount_paise == 0
    assert "free over ₹599" in free.label
    assert at.total_paise < below.total_paise


def test_packaging_cap() -> None:
    result = price_cart([(25, 9)], distance_km=0)
    assert next(line.amount_paise for line in result.lines if line.code == "packaging") == 4000


@given(
    st.lists(st.tuples(st.integers(1, 1000), st.integers(1, 20))),
    st.floats(min_value=0, max_value=100),
)
def test_price_lines_and_determinism(items: list[tuple[int, int]], distance: float) -> None:
    result = price_cart(items, distance_km=distance)
    assert result == price_cart(items, distance_km=distance)
    assert result.total_paise == sum(line.amount_paise for line in result.lines)
    assert all(line.amount_paise >= 0 for line in result.lines)


@given(st.integers(1, 1000), st.integers(1, 19), st.floats(min_value=0, max_value=100))
def test_quantity_monotonic_within_delivery_tier(price: int, qty: int, distance: float) -> None:
    before = price_cart([(price, qty)], distance_km=distance)
    after = price_cart([(price, qty + 1)], distance_km=distance)
    if not price * qty < 599 <= price * (qty + 1):
        assert after.total_paise >= before.total_paise
