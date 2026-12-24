from __future__ import annotations

import json
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from twiggy_api.policy.ontology import (
    CANONICAL,
    SYNONYMS,
    dish_allergens,
    infer_from_name,
    resolve,
    resolve_user_allergens,
)

DATA = Path(__file__).resolve().parents[4] / "data" / "twiggy_genie_v1" / "dishes.json"


@pytest.mark.parametrize(
    ("term", "expected"),
    [
        ("groundnut", {"peanut"}),
        ("Peanuts", {"peanut"}),
        ("cashew", {"tree_nut"}),
        ("Kaju", {"tree_nut"}),
        ("tree nuts", {"tree_nut"}),
        ("tree_nut", {"tree_nut"}),
        ("nuts", {"peanut", "tree_nut"}),
        ("paneer", {"dairy"}),
        ("lactose", {"dairy"}),
        ("prawns", {"shellfish"}),
        ("seafood", {"fish", "shellfish"}),
        ("maida", {"gluten"}),
        ("soya", {"soy"}),
        ("may contain peanuts", {"peanut"}),
        ("traces of almonds", {"tree_nut"}),
        ("allergic to cashews", {"tree_nut"}),
    ],
)
def test_user_terms_resolve_conservatively(term: str, expected: set[str]) -> None:
    res = resolve_user_allergens([term])
    assert res.codes == expected
    assert res.unknown == ()


def test_may_contain_is_reported_and_blocks() -> None:
    res = resolve_user_allergens(["may contain sesame"])
    assert res.codes == {"sesame"}
    assert res.may_contain == {"sesame"}


def test_unknown_terms_are_surfaced_not_dropped() -> None:
    res = resolve_user_allergens(["kryptonite", "egg"])
    assert res.codes == {"egg"}
    assert res.unknown == ("kryptonite",)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Fish Fry (Large)", {"fish"}),
        ("Prawn Koliwada", {"shellfish"}),
        ("Paneer Tikka", {"dairy"}),
        ("Kaju Katli", {"tree_nut"}),
        ("Peanut Chikki", {"peanut"}),
        ("Peanut Butter Toast", {"peanut"}),  # "butter" alone is not evidence
        ("Coconut Chutney", set()),  # coconut is not a tree nut here, and no "nut" word
        ("Masala Dosa", set()),
        ("Mango Lassi", {"dairy"}),
    ],
)
def test_name_inference(name: str, expected: set[str]) -> None:
    assert infer_from_name(name) == expected


def test_dish_allergens_union_and_unknown_label_raises() -> None:
    assert dish_allergens(["gluten"], "Fish Fry") == {"gluten", "fish"}
    with pytest.raises(ValueError, match="unknown allergen"):
        dish_allergens(["glutten"], "Naan")


def test_every_synonym_maps_to_canonical_codes() -> None:
    for codes in SYNONYMS.values():
        assert codes <= CANONICAL


def test_full_dataset_normalizes_without_unknown_labels() -> None:
    dishes = json.loads(DATA.read_text(encoding="utf-8"))
    for d in dishes:
        codes = dish_allergens(d["allergens"], d["name"])
        assert set(d["allergens"]) <= codes  # never loses a dataset label


@given(st.lists(st.sampled_from(sorted(SYNONYMS)), max_size=6))
def test_resolution_is_monotone(terms: list[str]) -> None:
    """Adding a term can only add codes — never remove protection."""
    base = resolve_user_allergens(terms).codes
    more = resolve_user_allergens([*terms, "peanut"]).codes
    assert base <= more


def test_blank_terms_are_ignored_and_a_phrase_inside_a_sentence_is_found() -> None:
    assert resolve(["", "   "]).codes == frozenset()
    assert resolve(["severe tree nut allergy"]).codes == {"tree_nut"}
