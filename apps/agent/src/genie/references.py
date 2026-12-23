"""Resolve "it", "the paneer" and "make it two" against the cart. Pure code: the model
says which words the user used, and this decides which line they point to."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel

from genie.ask_act import Question
from genie.parser import Request
from genie.state import CartLine, ConversationState
from twiggy_api.policy.ontology import infer_from_name

_WORD = re.compile(r"[a-z]+")
_VAGUE = {"it", "that", "this", "them", "one", "ones", "the", "a", "my", "dish", "item", "thing"}


class CartEdit(BaseModel):
    action: Literal["set", "remove", "swap", "add", "clear"]
    line: CartLine | None = None
    quantity: int = 0


def _words(text: str) -> set[str]:
    return {w.rstrip("s") for w in _WORD.findall(text.lower())} - _VAGUE


def match_line(target: str, lines: list[CartLine]) -> list[CartLine]:
    """Cart lines the words could mean, best matches only."""
    wanted = _words(target)
    if not wanted:
        return []
    scored = [(len(wanted & _words(line.name)), line) for line in lines]
    best = max((score for score, _ in scored), default=0)
    if best:
        return [line for score, line in scored if score == best]
    # "the prawns" may be on the menu as "Jhinga Masala": compare by allergen family.
    family = infer_from_name(target)
    return [line for line in lines if family & infer_from_name(line.name)] if family else []


def _which(lines: list[CartLine]) -> Question:
    return Question(
        reason="which_line",
        text="Which one do you mean?",
        options=[line.name for line in lines[:4]],
    )


def resolve_edit(request: Request, state: ConversationState) -> CartEdit | Question:
    lines = state.cart.lines
    if request.edit_action == "clear":
        return CartEdit(action="clear")
    if request.edit_action == "add":
        return CartEdit(action="add", quantity=request.spec.quantity or 1)

    found = match_line(request.edit_target, lines)
    if not found and not _words(request.edit_target):
        # "it": the dish touched last, or the only one there is.
        last = [line for line in lines if line.dish_id == state.last_touched_dish]
        found = last or (lines if len(lines) == 1 else [])
    if len(found) != 1:
        return _which(found or lines)
    line = found[0]
    if request.edit_action == "remove":
        return CartEdit(action="remove", line=line)
    # An explicit quantity wins: the model sometimes carries "spicy" over from before.
    if request.edit_action == "swap" or (
        request.edit_action == "none" and request.spice_change != "none"
    ):
        return CartEdit(action="swap", line=line, quantity=line.quantity)
    quantity = request.spec.quantity or request.spec.party_size
    if quantity is None:
        return Question(
            reason="how_many", text=f"How many {line.name}?", options=["1", "2", "3", "4"]
        )
    return CartEdit(action="set", line=line, quantity=quantity)
