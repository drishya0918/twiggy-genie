from __future__ import annotations

from typing import Any

from genie.llm import strict_schema
from genie.parser import ParsedTurn, _context, count_in, validate
from genie.state import CartLine, CartSnapshot, ConversationState


def test_synonyms_become_canonical_allergens_and_unknown_ones_surface() -> None:
    request = validate({"kind": "order", "avoid_allergens": ["groundnuts", "kryptonite"]})
    assert request.spec.avoid_allergens == ["peanut"]
    assert request.unknown_allergens == ["kryptonite"]


def test_bad_fields_are_dropped_one_by_one() -> None:
    request = validate(
        {
            "kind": "order",
            "dish_query": "paneer tikka",
            "max_total_inr": -5,
            "quantity": 9000,
            "cuisine": "Martian",
            "spice": "spicy",
            "edit_action": "hack",
        }
    )
    assert request.kind == "order"
    assert request.spec.dish_query == "paneer tikka"
    assert request.spec.spice_range == (3, None)
    assert request.spec.max_total_inr is None
    assert request.spec.quantity is None
    assert request.spec.cuisine is None
    assert request.edit_action == "none"


def test_words_that_never_name_a_dish_are_dropped() -> None:
    query = {"kind": "order", "dish_query": "light jain lunch", "light": True}
    assert validate(query).spec.dish_query == ""
    assert validate({"dish_query": "Veg Thali"}).spec.dish_query == "Thali"
    assert validate({"dish_query": "spicy chicken biryani"}).spec.dish_query == "chicken biryani"


def test_a_count_the_model_left_out_is_read_from_the_message() -> None:
    assert count_in("make it two") == 2
    assert count_in("3 please") == 3
    assert count_in("make it cheaper than ₹300") is None
    assert count_in("two or three") is None
    assert count_in("make it 500") is None


def test_empty_answer_is_a_harmless_chat_turn() -> None:
    assert validate({}).kind == "chat"


def test_schema_is_strict_everywhere() -> None:
    def walk(node: Any) -> None:
        if isinstance(node, dict):
            if "properties" in node:
                assert node["required"] == list(node["properties"])
                assert node["additionalProperties"] is False
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(strict_schema(ParsedTurn))


def test_the_cart_gives_the_model_context_for_references() -> None:
    line = CartLine(dish_id="D0001", name="Masala Dosa", quantity=1)
    state = ConversationState(cart=CartSnapshot(lines=[line]))
    assert "1 x Masala Dosa" in _context(state, "make it two")[1]["content"]
