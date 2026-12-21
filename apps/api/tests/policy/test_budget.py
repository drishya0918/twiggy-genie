from hypothesis import given
from hypothesis import strategies as st

from twiggy_api.policy.budget import ack_matches, rupees, step_up_reasons


def codes(total: int, budget: int | None) -> list[str]:
    reasons = step_up_reasons(total, budget_inr=budget, high_value_threshold_inr=2000)
    return [r.code for r in reasons]


def test_threshold_is_strictly_above_2000() -> None:
    assert codes(200_000, None) == []
    assert codes(200_001, None) == ["HIGH_VALUE_ORDER"]


def test_budget() -> None:
    assert codes(50_000, 500) == []
    assert codes(50_001, 500) == ["OVER_BUDGET"]
    assert codes(250_000, 500) == ["HIGH_VALUE_ORDER", "OVER_BUDGET"]


def test_ack_forms() -> None:
    assert ack_matches("2340", 234_000)
    assert ack_matches("₹2,340", 234_000)
    assert ack_matches(2340, 234_000)
    assert ack_matches("2341", 234_050)  # rounds up
    assert not ack_matches("yes", 234_000)
    assert not ack_matches(None, 234_000)
    assert not ack_matches("234", 234_000)


@given(st.integers(min_value=0, max_value=10**9))
def test_rupees_never_understates(paise: int) -> None:
    assert rupees(paise) * 100 >= paise > (rupees(paise) - 1) * 100 or paise == 0
