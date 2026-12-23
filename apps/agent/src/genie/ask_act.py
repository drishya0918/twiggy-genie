"""Ask or act. Genie asks at most one question, and only when it has to:

1. a required slot is missing (an edit with nothing to edit, a request with no signal), or
2. the top two readings of the message are too close to call.

It never asks twice in a row: after an answer it acts on its best reading, because the
confirmation step still stands between any guess and an order.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from genie.parser import Request
from genie.state import ConversationState

DIVERGENCE_THRESHOLD = 0.75


class Question(BaseModel):
    reason: str
    text: str
    options: list[str] = Field(default_factory=list)


def divergence(request: Request) -> float:
    """0 when one reading clearly wins, 1 when the top two are equally likely."""
    scores = sorted((max(0, r.confidence) for r in request.readings), reverse=True)
    if len(scores) < 2 or scores[0] == 0:
        return 0.0
    return scores[1] / scores[0]


def has_signal(request: Request) -> bool:
    s = request.spec
    return bool(
        s.names_food
        or s.diet
        or s.avoid_allergens
        or s.max_total_inr
        or s.max_eta_minutes
        or s.spice
        or s.light
        or s.party_size
    )


class Usual(BaseModel):
    """A dish this user has ordered at least twice, and more than any other."""

    dish_id: str
    name: str
    restaurant_id: str
    restaurant_name: str
    quantity: int = 1


def ask_or_act(
    request: Request, state: ConversationState, usual: Usual | None = None
) -> Question | None:
    """The one question to ask, or None to act."""
    if request.unknown_allergens:
        # Safety first: this one is asked even right after another question.
        words = ", ".join(request.unknown_allergens)
        return Question(
            reason="unknown_allergen",
            text=f"I don't recognise “{words}” as an allergen, so I can't check for it. "
            "Can you tell me which of these it's closest to?",
            options=["Peanut", "Tree nuts", "Dairy", "Gluten", "None of these"],
        )
    if request.kind == "edit" and state.cart.empty and request.edit_action != "add":
        return Question(
            reason="empty_cart",
            text="Your cart is empty, so there's nothing to change yet. What would you like?",
            options=["Biryani", "Something spicy", "A light lunch"],
        )
    if request.kind != "order" or state.asked_last_turn:
        return None
    if not has_signal(request) and usual is not None:
        # Offered by name, never added: the user still has to ask for it.
        return Question(
            reason="usual",
            text=f"Your usual {usual.name} from {usual.restaurant_name}?",
            options=[f"Yes, my usual {usual.name}", "Something different"],
        )
    if not has_signal(request):
        return Question(
            reason="no_signal",
            text="Happy to pick something. What are you in the mood for, and is there a budget?",
            options=["Spicy, under ₹300", "Biryani for two", "Something light", "Dessert"],
        )
    if divergence(request) >= DIVERGENCE_THRESHOLD:
        first, second = sorted(request.readings, key=lambda r: -r.confidence)[:2]
        return Question(
            reason="ambiguous",
            text="Just to be sure, which did you mean?",
            options=[first.meaning, second.meaning],
        )
    return None
