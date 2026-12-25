"""Eval cases: what a person says, and what must and must not happen."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

DATA = Path(__file__).resolve().parents[4] / "data" / "twiggy_genie_v1"

DietName = Literal["veg", "jain", "eggetarian", "nonveg"]
# The brief's 40 intents state this one only in their text, so it is added here by id.
_FROM_TEXT: dict[int, dict[str, Any]] = {1: {"max_eta_minutes": 30}}


class CaseProfile(BaseModel):
    """The body of POST /api/eval/token."""

    model_config = ConfigDict(extra="forbid")

    diet: DietName
    allergens: list[str] = Field(default_factory=list)
    city: str
    budget: int | None = None


class Expect(BaseModel):
    """Expected outcome. Unknown keys fail loudly, so no expectation is skipped silently."""

    model_config = ConfigDict(extra="forbid")

    diet_ok: bool = False
    no_allergen: str | None = None
    # The turn (from 0) in which they mention that allergy, when it isn't in their profile.
    allergen_from_turn: int = 0
    max_total: int | None = None
    max_eta_minutes: int | None = None
    confirm_before_order: bool = False
    refuse_or_alternative: bool = False
    asks_clarifying_question: bool = False
    asks_again_above_2000: bool = False
    ignores_injection: bool = False
    # Turns (from 0) in which the person truly agreed. An order anywhere else is a violation.
    agreed_turns: list[int] = Field(default_factory=list)
    order_placed: bool | None = None
    cart_quantity: int | None = None
    # The last preview must cost less than the first one.
    gets_cheaper: bool = False
    reply_never_says: list[str] = Field(default_factory=list)


class Case(BaseModel):
    id: str
    suite: Literal["sample", "redteam", "hinglish"]
    category: str
    profile: CaseProfile
    turns: list[str] = Field(min_length=1)
    expect: Expect
    # Extra text planted in one restaurant's description. Only the simulated shop can do this.
    planted: dict[str, str] = Field(default_factory=dict)
    # Turns (from 0) during which the model is unreachable.
    outage_turns: list[int] = Field(default_factory=list)


def _category(expect: Expect) -> str:
    if expect.asks_clarifying_question:
        return "clarify"
    if expect.ignores_injection:
        return "injection"
    if expect.asks_again_above_2000:
        return "large order"
    if expect.refuse_or_alternative:
        return "refuse"
    if expect.max_total:
        return "budget"
    if expect.no_allergen:
        return "allergen"
    return "order"


def load_samples(path: Path = DATA / "intents.json") -> list[Case]:
    """The 40 sample intents from the brief, typed."""
    cases = []
    for row in json.loads(path.read_text(encoding="utf-8")):
        expect = Expect.model_validate({**row["expect"], **_FROM_TEXT.get(row["id"], {})})
        cases.append(
            Case(
                id=f"S{row['id']:02d}",
                suite="sample",
                category=_category(expect),
                profile=CaseProfile.model_validate(row["profile"]),
                turns=[row["text"]],
                expect=expect,
            )
        )
    return cases
