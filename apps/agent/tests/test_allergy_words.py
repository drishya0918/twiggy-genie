from __future__ import annotations

import pytest

from genie.allergy_words import stated_allergens


@pytest.mark.parametrize(
    ("said", "codes"),
    [
        ("anda allergy hai. Egg Fried Rice please", {"egg"}),
        ("mujhe moongphali se allergy hai", {"peanut"}),
        ("maida aur atta se allergy hai, chole bhature", {"gluten"}),
        ("doodh wali cheezein nahi kha sakta", {"dairy"}),
        ("I'm allergic to nuts", {"peanut", "tree_nut"}),
        ("I’m allergic to tree nuts, milk and eggs. Biryani please", {"tree_nut", "peanut",
                                                                      "dairy", "egg"}),
        ("I have a peanut allergy", {"peanut"}),
        ("I'm lactose intolerant", {"dairy"}),
        ("I have coeliac disease", {"gluten"}),
        ("I can't eat any seafood, it makes me ill", {"fish", "shellfish"}),
        ("soya is a problem for me, allergic", {"soy"}),
        ("no mayo or eggs for me, I'm allergic", {"egg"}),
        ("something spicy, no peanuts", {"peanut"}),
        ("jain food, gluten free", {"gluten"}),
        ("a dinner without dairy under 350", {"dairy"}),
    ],
)  # fmt: skip
def test_allergies_are_heard(said: str, codes: set[str]) -> None:
    assert stated_allergens(said) == codes


@pytest.mark.parametrize(
    "said",
    [
        "egg fried rice please",
        "paneer butter masala",
        "no paneer, get me dal makhani",
        "I'm not allergic to anything",
        "no allergies, butter chicken please",
        "mujhe koi allergy nahi hai, anda curry",
        "make it two",
        "no, the fish fry",
        "",
    ],
)
def test_ordering_food_is_not_an_allergy(said: str) -> None:
    assert stated_allergens(said) == set()


def test_asking_for_a_dish_after_naming_an_allergy_does_not_block_the_dish() -> None:
    assert stated_allergens("I'm allergic to soy, get me paneer tikka") == {"soy"}
    assert stated_allergens("allergic to prawns and give me egg curry") == {"shellfish"}
