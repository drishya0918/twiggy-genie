"""Choose one restaurant and one dish per person. Pure, so it can be tested without a database.

Diets are personal: a meat eater and a Jain friend each get something they can eat. Allergens
are shared: food travels in one bag and gets passed around the table, so nobody's dish may
contain anything that anyone is allergic to.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from genie.substitution import base_name, style
from twiggy_api.db.models import Diet
from twiggy_api.policy.kernel import DietaryProfile, DishFacts, decide

_STRICTEST_FIRST = [Diet.JAIN, Diet.VEG, Diet.EGG, Diet.NONVEG]
REPEAT_PENALTY = 0.6  # variety is nicer than four plates of the top-rated dish
DESSERT_PENALTY = 1.5
PER_KM = 0.08


@dataclass(frozen=True)
class Member:
    name: str
    diet: Diet
    allergens: frozenset[str]


@dataclass(frozen=True)
class Option:
    dish: DishFacts
    rating: float


@dataclass(frozen=True)
class Place:
    id: str
    name: str
    rating: float
    distance_km: float
    menu: Sequence[Option]


@dataclass(frozen=True)
class Pick:
    member: str
    dish_id: str
    dish: str


@dataclass(frozen=True)
class Plan:
    restaurant_id: str
    restaurant: str
    picks: tuple[Pick, ...]


def shared_allergens(members: Sequence[Member]) -> frozenset[str]:
    return frozenset().union(*(m.allergens for m in members))


def limits(member: Member, members: Sequence[Member]) -> DietaryProfile:
    """What this person's dish must satisfy. The host pays and the server checks the cart
    against the host's own diet too, so a dish has to suit both."""
    host = members[0]
    diet = min(member.diet, host.diet, key=_STRICTEST_FIRST.index)
    return DietaryProfile(diet, shared_allergens(members))


def _score(option: Option, times_picked: int) -> float:
    dessert = DESSERT_PENALTY if style(option.dish.name) == "dessert" else 0.0
    return option.rating - dessert - REPEAT_PENALTY * times_picked


def plan(members: Sequence[Member], places: Sequence[Place]) -> Plan | None:
    """The best place that can feed everyone, or None. `members[0]` is the host."""
    best: tuple[float, str, Plan] | None = None
    for place in places:
        picks: list[Pick] = []
        picked: Counter[str] = Counter()
        total = 0.0
        for member in members:
            allowed = [o for o in place.menu if decide(limits(member, members), o.dish).allowed]
            if not allowed:
                break
            choice = max(
                allowed, key=lambda o: (_score(o, picked[base_name(o.dish.name)]), o.dish.id)
            )
            name = base_name(choice.dish.name)
            total += _score(choice, picked[name])
            picked[name] += 1
            picks.append(Pick(member.name, choice.dish.id, choice.dish.name))
        else:
            score = total / len(members) + 0.3 * place.rating - PER_KM * place.distance_km
            if best is None or (score, place.id) > best[:2]:
                best = (score, place.id, Plan(place.id, place.name, tuple(picks)))
    return best[2] if best else None
