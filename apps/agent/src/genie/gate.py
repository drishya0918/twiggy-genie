"""The confirmation gate: the only code in Genie that can place an order.

The model is never consulted here and never sees `place_order`. A yes is recognised by a
closed vocabulary over the whole message, so "yes but make it two" is not a yes. It counts
only for a preview the user has already been shown, in a later turn. When the server wants
the amount confirmed twice, the first yes only moves to the second question.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel

from genie.hindi import romanise
from genie.mcp_client import ToolCallError, Tools
from genie.state import ConversationState, PendingConfirmation

Answer = Literal["yes", "no", "other"]
_YES = frozenset(
    [
        "yes",
        "yeah",
        "yep",
        "yup",
        "haan",
        "han",
        "haanji",
        "ji",
        "confirm",
        "confirmed",
        "proceed",
        "sure",
        "absolutely",
    ]
)
_YES_PHRASES = (
    ("go", "ahead"), ("do", "it"), ("place", "it"), ("place", "order"), ("place", "the", "order"),
    ("order", "it"), ("order", "kar", "do"), ("kar", "do"), ("book", "it"),
    ("mangwa", "do"), ("bhej", "do"),
)  # fmt: skip
_NO = frozenset(
    [
        "rehne",
        "no",
        "nope",
        "nah",
        "nahi",
        "nahin",
        "cancel",
        "stop",
        "dont",
        "don't",
        "not",
        "never",
        "wait",
        "mat",
    ]
)
_FILLER = frozenset(
    [
        "karo",
        "karna",
        "mangwa",
        "bhej",
        "fine",
        "alright",
        "then",
        "thik",
        "theek",
        "hai",
        "accha",
        "bilkul",
        "please",
        "pls",
        "ok",
        "okay",
        "and",
        "i",
        "the",
        "it",
        "this",
        "that",
        "order",
        "now",
        "thanks",
        "thank",
        "you",
        "go",
        "ahead",
        "do",
        "place",
        "book",
        "kar",
        "a",
        "my",
        "for",
        "me",
        "am",
        "want",
        "to",
        "is",
        "correct",
        "looks",
        "good",
        "great",
        "perfect",
        "all",
        "with",
    ]
)


_TWO_OF_IT = re.compile(r"\bdo\s+(?:kar|karo|bhej|mangwa|order|de)\b")


_ABOUT_TIME = frozenset(["schedule", "at", "deliver", "send", "instead", "later", "make", "change",
                         "time", "kar", "karna", "bhejna", "dena"])  # fmt: skip


def only_about_time(rest: str) -> bool:
    """With the time taken out, is there nothing left but "make it" or "yes, please"?"""
    words = re.findall(r"[a-z']+|[\u0900-\u097f]+|\d+", rest)
    return all(w in _ABOUT_TIME or w in _FILLER or w in _YES for w in words)


def read_answer(text: str) -> Answer:
    # An unknown Hindi word stays a word, so "yes मत करो" can never be read as "yes".
    text = romanise(text).lower().replace("’", "'")
    # "kar do" is "do it", but "do kar do" is "make it two". When in doubt, it isn't a yes.
    if _TWO_OF_IT.search(text):
        return "other"
    words = re.findall(r"[a-z']+|[\u0900-\u097f]+|\d+", text)
    if not words or len(words) > 12:
        return "other"
    if any(w in _NO for w in words):
        # "no" with a request attached ("no, make it veg") is an edit, not just a no.
        return "no" if all(w in _NO or w in _FILLER or w in _YES for w in words) else "other"
    if "?" in text or any(w not in _YES and w not in _FILLER for w in words):
        return "other"
    phrase = any(tuple(words[i : i + len(p)]) == p for p in _YES_PHRASES for i in range(len(words)))
    return "yes" if phrase or any(w in _YES for w in words) else "other"


class GateResult(BaseModel):
    outcome: Literal["placed", "needs_second_yes", "declined", "expired", "refused", "unclear"]
    order: dict[str, Any] | None = None
    amount_inr: int | None = None
    code: str = ""
    message: str = ""


def amount_inr(pending: PendingConfirmation) -> int:
    return -(-pending.total_paise // 100)


async def pass_gate(
    answer: Answer, state: ConversationState, tools: Tools, *, now: datetime
) -> GateResult:
    """Handle a yes or no to the preview on screen. Mutates `state.pending`."""
    pending = state.pending
    if pending is None or answer == "other":
        raise ValueError("the gate needs a pending preview and a clear answer")
    if answer == "no":
        state.pending = None
        return GateResult(outcome="declined")
    if now >= pending.expires_at - timedelta(seconds=3):
        state.pending = None
        return GateResult(outcome="expired")
    if pending.step_up_required and pending.stage == "first":
        state.pending = pending.model_copy(update={"stage": "step_up"})
        return GateResult(outcome="needs_second_yes", amount_inr=amount_inr(pending))
    # Only reached on a second yes, to a question that named this exact amount.
    ack = str(amount_inr(pending)) if pending.stage == "step_up" else None
    state.pending = None  # one attempt per yes, whatever happens next
    tools.firewall.confirmation_id = pending.confirmation_id
    try:
        yes = {"confirmation_id": pending.confirmation_id, "step_up_ack": ack}
        if pending.place_at:
            order = await tools("schedule_order", place_at=pending.place_at.isoformat(), **yes)
        else:
            order = await tools("place_order", **yes)
    except ToolCallError as failure:
        if failure.code == "CONFIRMATION_EXPIRED":
            return GateResult(outcome="expired")
        if failure.code == "UNAVAILABLE":
            # The order may or may not exist. Never retry this one, and never guess.
            return GateResult(
                outcome="unclear",
                message="I lost contact while placing your order, so I'm not sure it went "
                "through. Please check your orders before trying again.",
            )
        return GateResult(outcome="refused", code=failure.code, message=failure.message)
    finally:
        tools.firewall.confirmation_id = None
    state.last_order_id = order["order_id"]
    state.place_at = None
    state.cart = type(state.cart)()
    state.last_touched_dish = None
    return GateResult(outcome="placed", order=order)
