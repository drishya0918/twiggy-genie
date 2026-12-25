"""Conversation state that survives between turns.

Only plain JSON-friendly data lives here, so it can be stored in Postgres and replayed in
tests. Anything safety-relevant (the pending confirmation, which ids came from tools) is
written by code; the model never edits state directly.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal, TypedDict

from pydantic import BaseModel, Field

from genie.spec import ConstraintSpec

MAX_MESSAGES = 12


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class PendingConfirmation(BaseModel):
    """A preview the user has been shown. `stage` moves to "step_up" after the first yes
    when the server requires the amount to be confirmed a second time."""

    confirmation_id: str
    total_paise: int
    expires_at: datetime
    step_up_required: bool
    stage: Literal["first", "step_up"] = "first"
    # When to send it. The person is shown this time, and their yes covers it.
    place_at: datetime | None = None


class CartLine(BaseModel):
    dish_id: str
    name: str
    quantity: int


class CartSnapshot(BaseModel):
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    lines: list[CartLine] = Field(default_factory=list)
    total_paise: int = 0

    @property
    def empty(self) -> bool:
        return not self.lines


class ConversationState(BaseModel):
    messages: list[Message] = Field(default_factory=list)
    constraints: ConstraintSpec = Field(default_factory=ConstraintSpec)
    cart: CartSnapshot = Field(default_factory=CartSnapshot)
    pending: PendingConfirmation | None = None
    # Set when they ask for later, and kept while the cart changes.
    place_at: datetime | None = None
    # Ids returned by tools in this conversation: the only ones a write may use.
    known_ids: list[str] = Field(default_factory=list)
    last_touched_dish: str | None = None
    last_order_id: str | None = None
    asked_last_turn: bool = False

    def remember(self, role: Literal["user", "assistant"], content: str) -> None:
        self.messages = [*self.messages, Message(role=role, content=content)][-MAX_MESSAGES:]

    def learn_ids(self, ids: set[str]) -> None:
        known = dict.fromkeys(self.known_ids)
        known.update(dict.fromkeys(sorted(ids)))
        self.known_ids = list(known)[-600:]


def _merge(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    return {**left, **right}


class TurnState(TypedDict, total=False):
    """LangGraph state for one turn. `conversation` outlives it; the rest is scratch."""

    conversation: ConversationState
    user_text: str
    route: str
    # Verified facts for the reply. The model may only talk about what is in here.
    facts: Annotated[dict[str, Any], _merge]
    reply: str
