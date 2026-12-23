from __future__ import annotations

import pytest

from genie.ask_act import Usual, ask_or_act, divergence
from genie.parser import Reading, Request
from genie.spec import ConstraintSpec
from genie.state import CartLine, CartSnapshot, ConversationState


def _reason(request: Request, state: ConversationState | None = None) -> str | None:
    question = ask_or_act(request, state or ConversationState())
    return question.reason if question else None


@pytest.mark.parametrize(
    "spec",
    [
        ConstraintSpec(light=True, diet="jain"),  # "get me a light jain lunch"
        ConstraintSpec(diet="jain", avoid_allergens=["gluten"]),
        ConstraintSpec(cuisine="Desserts", max_total_inr=150),
        ConstraintSpec(party_size=3, max_total_inr=900),
        ConstraintSpec(restaurant="Spice House 7"),
    ],
)
def test_acts_when_there_is_something_to_go_on(spec: ConstraintSpec) -> None:
    assert _reason(Request(kind="order", spec=spec)) is None


def test_asks_when_a_required_slot_is_missing() -> None:
    assert _reason(Request(kind="order")) == "no_signal"  # "something nice"
    two = Request(kind="edit", edit_action="set_quantity", spec=ConstraintSpec(quantity=2))
    assert _reason(two) == "empty_cart"  # "make it two" with nothing in the cart
    cart = CartSnapshot(lines=[CartLine(dish_id="D0001", name="Dosa", quantity=1)])
    assert _reason(two, ConversationState(cart=cart)) is None


def test_the_usual_is_offered_only_for_a_vague_request() -> None:
    usual = Usual(dish_id="D1", name="Dosa", restaurant_id="R1", restaurant_name="Tiffin Co")
    vague = ask_or_act(Request(kind="order"), ConversationState(), usual)
    assert vague is not None
    assert vague.text == "Your usual Dosa from Tiffin Co?"
    clear = Request(kind="order", spec=ConstraintSpec(cuisine="Chinese"))
    assert ask_or_act(clear, ConversationState(), usual) is None


def test_asks_once_when_readings_are_too_close() -> None:
    request = Request(
        kind="order",
        spec=ConstraintSpec(dish_query="rolls"),
        readings=[
            Reading(meaning="Kathi roll", confidence=52),
            Reading(meaning="Spring roll", confidence=48),
        ],
    )
    assert divergence(request) > 0.9
    assert _reason(request) == "ambiguous"
    assert _reason(request, ConversationState(asked_last_turn=True)) is None


def test_an_unknown_allergen_is_always_asked_about() -> None:
    request = Request(kind="order", unknown_allergens=["kryptonite"])
    assert _reason(request, ConversationState(asked_last_turn=True)) == "unknown_allergen"
