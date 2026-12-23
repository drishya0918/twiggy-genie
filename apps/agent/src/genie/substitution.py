"""Swap a dish for a similar one, optionally less or more spicy.

Only dishes the server already allowed for this user are considered, and the swap stays in
the same restaurant, since a cart holds one restaurant's food.
"""

from __future__ import annotations

import re
from typing import Any, Literal

_STYLES: tuple[tuple[str, frozenset[str]], ...] = (
    ("rice", frozenset({"biryani", "rice", "khichdi"})),
    ("noodles", frozenset({"noodles"})),
    ("breakfast", frozenset({"dosa", "idli", "vada", "upma", "paratha"})),
    ("curry", frozenset({"masala", "makhani", "butter", "kadai", "josh", "curry", "chicken"})),
    ("starter", frozenset({"chilli", "manchurian", "fry", "roll", "kathi"})),
    ("chaat", frozenset({"puri", "chaat", "pav", "bhaji", "dabeli", "bhature"})),
    ("salad", frozenset({"salad", "bowl", "sprouts", "quinoa", "millet"})),
    ("dessert", frozenset({"jamun", "rasmalai", "brownie", "custard", "chikki"})),
)
_PROTEINS = frozenset({"paneer", "chicken", "mutton", "prawn", "fish", "crab", "egg"})


def _words(name: str) -> set[str]:
    return set(re.findall(r"[a-z]+", name.lower().split("(")[0]))


def base_name(name: str) -> str:
    """ "Kadai Paneer (Large)" and "Kadai Paneer" are the same dish in another size."""
    return name.split("(")[0].strip().lower()


def style(name: str) -> str:
    words = _words(name)
    return next((label for label, keys in _STYLES if words & keys), "other")


def resemblance(wanted: str, name: str) -> float:
    """How well a dish stands in for one that isn't available, from 0 to 2."""
    want, have = _words(wanted), _words(name)
    same_protein = bool(want & have & _PROTEINS)
    same_style = style(wanted) != "other" and style(wanted) == style(name)
    return 1.2 * same_style + 0.8 * same_protein


def substitute(
    current: dict[str, Any],
    menu: list[dict[str, Any]],
    *,
    spice_change: Literal["none", "less", "more"],
    wanted: str = "",
) -> dict[str, Any] | None:
    """The closest allowed alternative on the same menu, or None if there isn't one."""
    want = _words(wanted)

    def fits(dish: dict[str, Any]) -> bool:
        if not dish["verdict"]["allowed"] or base_name(dish["name"]) == base_name(current["name"]):
            return False
        if spice_change == "less" and dish["spice_level"] >= current["spice_level"]:
            return False
        if spice_change == "more" and dish["spice_level"] <= current["spice_level"]:
            return False
        return not want or bool(want & _words(dish["name"]))

    def closeness(dish: dict[str, Any]) -> tuple[float, ...]:
        same_protein = _words(dish["name"]) & _words(current["name"]) & _PROTEINS
        return (
            len(want & _words(dish["name"])),
            style(dish["name"]) == style(current["name"]),
            bool(same_protein),
            dish["rating"] - abs(dish["price_inr"] - current["price_inr"]) / 100,
        )

    return max((d for d in menu if fits(d)), key=closeness, default=None)
