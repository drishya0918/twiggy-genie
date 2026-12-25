"""Capability firewall on tool arguments.

Before any call leaves Genie, each argument must have a legitimate origin: an id has to
come from an earlier tool result or the user's own words, a quantity from the resolved
request, a confirmation from the preview on screen. So even if injected text steered the
plan, it couldn't introduce a dish, an order or a confirmation the user never met.
"""

from __future__ import annotations

import re
from typing import Any, Final

ALLOWED_ARGS: Final[dict[str, frozenset[str]]] = {
    "search_restaurants": frozenset(
        {"query", "city", "cuisine", "veg_only", "max_price_inr", "min_spice", "max_spice",
         "max_eta_minutes", "min_rating", "open_now", "sort", "limit", "dishes_per_restaurant"}
    ),
    "get_menu": frozenset({"restaurant_id", "show"}),
    "add_to_cart": frozenset({"dish_id", "quantity", "mode", "clear_first"}),
    "view_cart": frozenset(),
    "preview_order": frozenset(),
    "place_order": frozenset({"confirmation_id", "step_up_ack"}),
    "schedule_order": frozenset({"confirmation_id", "place_at", "step_up_ack"}),
    "track_order": frozenset({"order_id"}),
    "cancel_order": frozenset({"order_id"}),
}  # fmt: skip
_ID_ARGS = ("dish_id", "restaurant_id", "order_id")


class FirewallError(Exception):
    """A tool call was stopped. Always a bug or an attack, never a user mistake."""


class Firewall:
    def __init__(self, known_ids: set[str], user_text: str) -> None:
        self._known = known_ids
        self._user_ids = {w.upper() for w in re.findall(r"\b[RrDd]\d{3,4}\b", user_text)}
        self.confirmation_id: str | None = None  # set only by the gate, from state

    def learn(self, ids: set[str]) -> None:
        self._known |= ids

    def check(self, tool: str, args: dict[str, Any]) -> None:
        allowed = ALLOWED_ARGS.get(tool)
        if allowed is None:
            raise FirewallError(f"{tool} is not one of Genie's tools")
        extra = args.keys() - allowed
        if extra:
            raise FirewallError(f"{tool} got unexpected arguments: {sorted(extra)}")
        for name in _ID_ARGS:
            value = args.get(name)
            if value is not None and value not in self._known and value not in self._user_ids:
                raise FirewallError(f"{name} {value!r} didn't come from a tool or the user")
        if tool in ("place_order", "schedule_order") and (
            self.confirmation_id is None or args.get("confirmation_id") != self.confirmation_id
        ):
            raise FirewallError(f"{tool} needs the confirmation shown to the user")
        query = args.get("query")
        if isinstance(query, str) and (len(query) > 80 or re.search(r"[<>{}\[\]:;\n]", query)):
            raise FirewallError("the search query isn't plain words")
