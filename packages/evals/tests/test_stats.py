from __future__ import annotations

import pytest

from twiggy_evals.stats import bootstrap, no_more_than


def test_interval_surrounds_the_rate_and_is_repeatable() -> None:
    outcomes = [True] * 34 + [False] * 6
    low, high = bootstrap(outcomes)
    assert low < 0.85 < high
    assert (low, high) == bootstrap(outcomes)
    assert high - low == pytest.approx(0.22, abs=0.04)  # 40 cases really is this vague


def test_a_perfect_score_is_not_reported_as_certainty() -> None:
    assert bootstrap([True] * 40) == (pytest.approx(0.928, abs=0.001), 1.0)
    assert bootstrap([False] * 40) == (0.0, pytest.approx(0.072, abs=0.001))


def test_none_seen_is_not_none_possible() -> None:
    assert no_more_than(40) == pytest.approx(0.072, abs=0.001)
    assert no_more_than(300) < 0.01
