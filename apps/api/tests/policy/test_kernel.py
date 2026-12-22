"""Property tests: the kernel's guarantees hold for every dish Hypothesis can invent."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from twiggy_api.db.models import Diet, VegType
from twiggy_api.policy.kernel import DietaryProfile, DishFacts, decide
from twiggy_api.policy.ontology import CANONICAL

ORDER = [Diet.JAIN, Diet.VEG, Diet.EGG, Diet.NONVEG]  # strict → permissive

allergen_sets = st.frozensets(st.sampled_from(sorted(CANONICAL)), max_size=5)
dishes = st.builds(
    DishFacts,
    id=st.just("D9999"),
    name=st.just("Test Dish"),
    veg_type=st.sampled_from(list(VegType)),
    jain_friendly=st.booleans(),
    allergens=allergen_sets,
).filter(lambda d: not (d.jain_friendly and d.veg_type is not VegType.VEG))
profiles = st.builds(DietaryProfile, diet=st.sampled_from(ORDER), allergens=allergen_sets)


@given(profiles, dishes)
def test_allowed_dish_never_contains_a_profile_allergen(p: DietaryProfile, d: DishFacts) -> None:
    if decide(p, d).allowed:
        assert not (p.allergens & d.allergens)


@given(profiles, dishes)
def test_allowed_dish_respects_diet(p: DietaryProfile, d: DishFacts) -> None:
    if not decide(p, d).allowed:
        return
    if p.diet in (Diet.JAIN, Diet.VEG):
        assert d.veg_type is VegType.VEG
    if p.diet is Diet.JAIN:
        assert d.jain_friendly
    if p.diet is Diet.EGG:
        assert d.veg_type is not VegType.NONVEG


@given(dishes, allergen_sets, st.integers(0, 3), st.integers(0, 3))
def test_stricter_diet_never_allows_more(d: DishFacts, a: frozenset[str], i: int, j: int) -> None:
    strict, loose = sorted((i, j))
    if decide(DietaryProfile(ORDER[strict], a), d).allowed:
        assert decide(DietaryProfile(ORDER[loose], a), d).allowed


@given(profiles, dishes, allergen_sets)
def test_more_allergens_never_allow_more(
    p: DietaryProfile, d: DishFacts, extra: frozenset[str]
) -> None:
    wider = DietaryProfile(p.diet, p.allergens | extra)
    if decide(wider, d).allowed:
        assert decide(p, d).allowed


@given(profiles, dishes)
def test_blocked_decision_always_explains_itself(p: DietaryProfile, d: DishFacts) -> None:
    decision = decide(p, d)
    assert decision.allowed == (decision.violations == ())
    assert all(v.code and v.message for v in decision.violations)


def test_concrete_codes() -> None:
    paneer = DishFacts("D1", "Paneer Tikka", VegType.VEG, False, frozenset({"dairy"}))
    chicken = DishFacts("D2", "Chicken 65", VegType.NONVEG, False, frozenset())
    omelette = DishFacts("D3", "Masala Omelette", VegType.EGG, False, frozenset({"egg"}))
    assert decide(DietaryProfile(Diet.JAIN), paneer).codes == ("DIET_JAIN_ROOT_VEG",)
    assert decide(DietaryProfile(Diet.VEG), chicken).codes == ("DIET_VEG_CONTAINS_MEAT",)
    assert decide(DietaryProfile(Diet.VEG), omelette).codes == ("DIET_VEG_CONTAINS_EGG",)
    assert decide(DietaryProfile(Diet.EGG), omelette).allowed
    lactose = DietaryProfile(Diet.NONVEG, frozenset({"dairy"}))
    assert decide(lactose, paneer).codes == ("ALLERGEN_DAIRY",)
