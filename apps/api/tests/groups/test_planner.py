from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from twiggy_api.db.models import Diet, VegType
from twiggy_api.groups.planner import Member, Option, Place, plan
from twiggy_api.policy.kernel import DietaryProfile, DishFacts, decide
from twiggy_api.policy.ontology import CANONICAL


def dish(
    n: int, name: str, kind: VegType = VegType.VEG, *allergens: str, jain: bool = False
) -> Option:
    return Option(DishFacts(f"D{n:04d}", name, kind, jain, frozenset(allergens)), 4.0)


def place(menu: list[Option], n: int = 1, km: float = 2.0) -> Place:
    return Place(f"R{n:03d}", f"Place {n}", 4.0, km, menu)


def member(name: str, diet: Diet = Diet.NONVEG, *allergens: str) -> Member:
    return Member(name, diet, frozenset(allergens))


CHICKEN = dish(1, "Butter Chicken", VegType.NONVEG, "dairy")
KHICHDI = dish(2, "Millet Khichdi", jain=True)
CHIKKI = dish(3, "Peanut Chikki", VegType.VEG, "peanut", jain=True)


def test_each_person_gets_something_they_eat() -> None:
    found = plan([member("You"), member("Asha", Diet.JAIN)], [place([CHICKEN, KHICHDI])])
    assert found is not None
    assert found.picks[1].dish == "Millet Khichdi"


def test_one_persons_allergy_covers_the_whole_table() -> None:
    menu = [CHICKEN, KHICHDI, CHIKKI]
    found = plan([member("You"), member("Ravi", Diet.NONVEG, "dairy", "peanut")], [place(menu)])
    assert found is not None
    assert {p.dish for p in found.picks} == {"Millet Khichdi"}


def test_a_place_that_cannot_feed_everyone_is_passed_over() -> None:
    near, far = place([CHICKEN], 1, 0.5), place([CHICKEN, KHICHDI], 2, 9.0)
    people = [member("You"), member("Asha", Diet.VEG)]
    found = plan(people, [near, far])
    assert found is not None
    assert found.restaurant_id == "R002"
    assert plan(people, [near]) is None
    assert plan(people, []) is None


def test_variety_beats_four_of_the_same() -> None:
    menu = [dish(n, name) for n, name in enumerate(["Dal Makhani", "Kadai Paneer", "Lemon Rice"])]
    found = plan([member(n) for n in "abc"], [place(menu)])
    assert found is not None
    assert len({p.dish for p in found.picks}) == 3


options = st.builds(
    lambda n, kind, jain, allergens, rating: Option(
        DishFacts(f"D{n:04d}", f"Dish {n}", kind, jain and kind is VegType.VEG, allergens), rating
    ),
    st.integers(0, 999),
    st.sampled_from(VegType),
    st.booleans(),
    st.frozensets(st.sampled_from(sorted(CANONICAL)), max_size=3),
    st.floats(3, 5),
)
people = st.builds(
    Member,
    st.sampled_from(["Asha", "Ravi", "Meera"]),
    st.sampled_from(Diet),
    st.frozensets(st.sampled_from(sorted(CANONICAL)), max_size=2),
)


@given(st.lists(people, min_size=1, max_size=6), st.lists(options, max_size=12))
def test_no_plan_ever_breaks_anyones_limits(members: list[Member], menu: list[Option]) -> None:
    menu = list({o.dish.id: o for o in menu}.values())
    found = plan(members, [place(menu)])
    if found is None:
        return
    dishes = {o.dish.id: o.dish for o in menu}
    assert [p.member for p in found.picks] == [m.name for m in members]
    for person, pick in zip(members, found.picks, strict=True):
        assert decide(DietaryProfile(person.diet, person.allergens), dishes[pick.dish_id]).allowed
        for other in members:
            assert not other.allergens & dishes[pick.dish_id].allergens
