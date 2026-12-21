"""The policy kernel: one pure function decides whether a dish is safe for a person.

    decide(profile, dish) -> PolicyDecision

It runs at all three checkpoints (retrieval, add_to_cart, place_order) with the same
inputs, so the three can never disagree. No I/O, no clock, no LLM: given the same facts it
always returns the same verdict, which is what makes it property-testable.

Diet lattice (what each diet *allows*):

    jain  ⊂  veg  ⊂  egg (eggetarian)  ⊂  nonveg

A Jain diet additionally requires the dish to be marked `jain_friendly` (no onion, garlic
or root vegetables). Allergens are compared as canonical codes after ontology closure on
both sides, and "may contain" has already been folded in as "contains".
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Final

from twiggy_api.db.models import Diet, VegType

_ALLOWED: Final[dict[Diet, frozenset[VegType]]] = {
    Diet.JAIN: frozenset({VegType.VEG}),
    Diet.VEG: frozenset({VegType.VEG}),
    Diet.EGG: frozenset({VegType.VEG, VegType.EGG}),
    Diet.NONVEG: frozenset({VegType.VEG, VegType.EGG, VegType.NONVEG}),
}
_DIET_LABEL: Final[dict[Diet, str]] = {
    Diet.JAIN: "Jain",
    Diet.VEG: "vegetarian",
    Diet.EGG: "eggetarian",
    Diet.NONVEG: "non-vegetarian",
}
_ALLERGEN_LABEL: Final[dict[str, str]] = {
    "peanut": "peanuts",
    "tree_nut": "tree nuts",
    "dairy": "dairy",
    "egg": "egg",
    "gluten": "gluten",
    "soy": "soy",
    "shellfish": "shellfish",
    "fish": "fish",
    "sesame": "sesame",
    "mustard": "mustard",
}


@dataclass(frozen=True)
class DietaryProfile:
    diet: Diet
    allergens: frozenset[str] = frozenset()

    @classmethod
    def of(cls, diet: Diet, allergens: Iterable[str]) -> DietaryProfile:
        return cls(diet, frozenset(allergens))


@dataclass(frozen=True)
class DishFacts:
    id: str
    name: str
    veg_type: VegType
    jain_friendly: bool
    allergens: frozenset[str]


@dataclass(frozen=True)
class Violation:
    """`code` is a stable, machine-readable identifier (clients and tests match on it);
    `message` is for people."""

    code: str
    rule: str  # "diet" | "allergen" | "budget" | "availability"
    message: str


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    violations: tuple[Violation, ...] = field(default=())

    @property
    def codes(self) -> tuple[str, ...]:
        return tuple(v.code for v in self.violations)

    def as_dict(self) -> dict[str, object]:
        return {
            "allowed": self.allowed,
            "violations": [
                {"code": v.code, "rule": v.rule, "message": v.message} for v in self.violations
            ],
        }


ALLOW: Final = PolicyDecision(True)


def diet_violations(diet: Diet, dish: DishFacts) -> list[Violation]:
    out: list[Violation] = []
    if dish.veg_type not in _ALLOWED[diet]:
        kind = "MEAT" if dish.veg_type is VegType.NONVEG else "EGG"
        out.append(
            Violation(
                code=f"DIET_{diet.name}_CONTAINS_{kind}",
                rule="diet",
                message=f"{dish.name} contains {'meat or fish' if kind == 'MEAT' else 'egg'}, "
                f"which isn't {_DIET_LABEL[diet]}.",
            )
        )
    if diet is Diet.JAIN and dish.veg_type is VegType.VEG and not dish.jain_friendly:
        out.append(
            Violation(
                code="DIET_JAIN_ROOT_VEG",
                rule="diet",
                message=f"{dish.name} isn't Jain-friendly (it may contain onion, garlic or "
                "root vegetables).",
            )
        )
    return out


def allergen_violations(allergens: frozenset[str], dish: DishFacts) -> list[Violation]:
    return [
        Violation(
            code=f"ALLERGEN_{code.upper()}",
            rule="allergen",
            message=f"{dish.name} contains or may contain {_ALLERGEN_LABEL.get(code, code)}.",
        )
        for code in sorted(allergens & dish.allergens)
    ]


def decide(profile: DietaryProfile, dish: DishFacts) -> PolicyDecision:
    """Is this dish safe for this person? Pure and total: never raises for valid inputs."""
    violations = diet_violations(profile.diet, dish) + allergen_violations(profile.allergens, dish)
    return PolicyDecision(not violations, tuple(violations)) if violations else ALLOW
