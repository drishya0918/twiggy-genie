from __future__ import annotations

from genie.ask_act import Question
from genie.parser import EditAction, Request
from genie.references import CartEdit, match_line, resolve_edit
from genie.spec import ConstraintSpec
from genie.state import CartLine, CartSnapshot, ConversationState

PANEER = CartLine(dish_id="D0001", name="Kadai Paneer (Large)", quantity=1)
RICE = CartLine(dish_id="D0002", name="Jeera Rice", quantity=2)


def _state(*lines: CartLine, last: str | None = None) -> ConversationState:
    return ConversationState(cart=CartSnapshot(lines=list(lines)), last_touched_dish=last)


def _edit(action: EditAction, target: str = "", quantity: int | None = None) -> Request:
    spec = ConstraintSpec(quantity=quantity)
    return Request(kind="edit", edit_action=action, edit_target=target, spec=spec)


def test_make_it_two_means_the_dish_touched_last() -> None:
    edit = resolve_edit(_edit("set_quantity", "it", 2), _state(PANEER, RICE, last="D0002"))
    assert edit == CartEdit(action="set", line=RICE, quantity=2)
    only = resolve_edit(_edit("set_quantity", "", 2), _state(PANEER))
    assert isinstance(only, CartEdit)
    assert only.line == PANEER


def test_a_leftover_spice_word_does_not_turn_make_it_two_into_a_swap() -> None:
    request = _edit("set_quantity", "", 2)
    request.spice_change = "more"
    assert resolve_edit(request, _state(PANEER)) == CartEdit(action="set", line=PANEER, quantity=2)


def test_it_is_a_question_when_two_dishes_could_be_meant() -> None:
    question = resolve_edit(_edit("set_quantity", "it", 2), _state(PANEER, RICE))
    assert isinstance(question, Question)
    assert question.options == ["Kadai Paneer (Large)", "Jeera Rice"]


def test_named_dishes_and_plurals_match() -> None:
    swap = resolve_edit(_edit("swap", "the paneer"), _state(PANEER, RICE))
    assert swap == CartEdit(action="swap", line=PANEER, quantity=1)
    gone = resolve_edit(_edit("remove", "rices"), _state(PANEER, RICE))
    assert gone == CartEdit(action="remove", line=RICE)


def test_an_unknown_target_never_guesses() -> None:
    assert isinstance(resolve_edit(_edit("remove", "naan"), _state(PANEER)), Question)
    assert match_line("naan", [PANEER]) == []


def test_less_spicy_without_naming_a_swap_is_a_swap() -> None:
    request = Request(kind="edit", edit_action="none", spice_change="less")
    edit = resolve_edit(request, _state(PANEER))
    assert isinstance(edit, CartEdit)
    assert edit.action == "swap"
