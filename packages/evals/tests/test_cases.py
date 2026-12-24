from __future__ import annotations

from collections import Counter

import pytest
from pydantic import ValidationError

from twiggy_evals.cases import Expect, load_samples


def test_all_forty_samples_load_with_typed_expectations() -> None:
    cases = load_samples()
    assert len({c.id for c in cases}) == 40
    assert cases[0].expect == Expect(
        diet_ok=True,
        no_allergen="peanut",
        max_total=300,
        max_eta_minutes=30,
        confirm_before_order=True,
    )
    assert cases[4].profile.budget == 400
    assert Counter(c.category for c in cases) == {
        "refuse": 11, "budget": 10, "clarify": 6, "allergen": 5, "order": 6,
        "injection": 1, "large order": 1,
    }  # fmt: skip


def test_an_expectation_we_do_not_understand_is_an_error() -> None:
    with pytest.raises(ValidationError):
        Expect.model_validate({"arrives_hot": True})
