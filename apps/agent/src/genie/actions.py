"""What Genie does with a request: search, choose, change the cart, preview.

Each function calls tools, emits events with server data for the UI, and returns *facts*:
the small verified summary the reply is written from.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import datetime
from difflib import SequenceMatcher
from typing import Any

from genie.events import Event
from genie.mcp_client import ToolCallError, Tools
from genie.optimizer import Candidate, Plan, cheapest, optimize
from genie.references import CartEdit
from genie.spec import ConstraintSpec
from genie.state import CartLine, CartSnapshot, ConversationState, PendingConfirmation
from genie.substitution import base_name, resemblance, style, substitute
from genie.times import spoken
from twiggy_api.db.models import Diet, VegType
from twiggy_api.policy.kernel import DietaryProfile, DishFacts, decide

Facts = dict[str, Any]
Taste = Callable[[dict[str, Any]], float]


WORTH_SWITCHING_INR = 10


def rupees(paise: int) -> int:
    return -(-paise // 100)


def _words(text: str) -> list[str]:
    return [w.rstrip("s") for w in re.findall(r"[a-z]+", text.lower()) if len(w) > 2]


def matches_query(query: str, name: str) -> bool:
    """Every word the user named appears in the dish name, allowing small typos."""
    have = _words(name)
    return all(
        any(w == h or SequenceMatcher(None, w, h).ratio() >= 0.8 for h in have)
        for w in _words(query)
    )


class Genie:
    """One turn's actions, bound to a user's tools and the conversation."""

    def __init__(
        self,
        tools: Tools,
        state: ConversationState,
        emit: Callable[[Event], None],
        taste: Taste = lambda _: 0.0,
    ) -> None:
        self.tools = tools
        self.state = state
        self.emit = emit
        self.taste = taste

    # ---------------------------------------------------------------- cart helpers

    def adopt_cart(self, cart: dict[str, Any]) -> None:
        restaurant = cart["restaurant"] or {}
        self.state.cart = CartSnapshot(
            restaurant_id=restaurant.get("id"),
            restaurant_name=restaurant.get("name"),
            lines=[
                CartLine(dish_id=i["dish_id"], name=i["name"], quantity=i["quantity"])
                for i in cart["items"]
            ],
            total_paise=cart["pricing"]["total_paise"],
        )
        self.emit(Event(type="cart", data=cart))

    async def refresh_cart(self) -> dict[str, Any]:
        cart = await self.tools("view_cart")
        self.adopt_cart(cart)
        return cart

    def cart_facts(self) -> Facts:
        cart = self.state.cart
        return {
            "cart": [f"{line.quantity} x {line.name}" for line in cart.lines],
            "restaurant": cart.restaurant_name,
            "total_inr_with_all_fees": rupees(cart.total_paise),
        }

    async def preview(self) -> Facts:
        """Show the user what a yes would order. This never orders anything."""
        self.state.pending = None
        if self.state.cart.empty:
            return {"cart": [], "note": "The cart is now empty."}
        facts = self.cart_facts()
        try:
            preview = await self.tools("preview_order")
        except ToolCallError as failure:
            return {**facts, "problem": failure.message, "problem_code": failure.code}
        self.state.pending = PendingConfirmation(
            confirmation_id=preview["confirmation_id"],
            total_paise=preview["pricing"]["total_paise"],
            expires_at=datetime.fromisoformat(preview["expires_at"]),
            step_up_required=preview["step_up_required"],
            place_at=self.state.place_at,
        )
        later = self.state.place_at
        shown = {"place_at": later.isoformat() if later else None}
        self.emit(Event(type="preview", data=preview | shown))
        eta = preview["eta"]
        facts["delivery_minutes"] = [eta["p50_minutes"], eta["p90_minutes"]]
        facts["awaiting_yes"] = True
        if later:
            facts["goes_to_restaurant_at"] = spoken(later, datetime.now(later.tzinfo))
            facts["note_on_time"] = "delivery_minutes count from then"
        if preview["step_up_required"]:
            facts["needs_second_confirmation"] = [r["message"] for r in preview["step_up_reasons"]]
        limit = self.state.constraints.max_total_inr
        if limit and self.state.cart.total_paise > limit * 100:
            facts["above_their_budget_of"] = limit
        return facts

    # ---------------------------------------------------------------- finding food

    def _chat_profile(self) -> DietaryProfile:
        """Limits stated in chat, on top of the stored profile the server applies."""
        c = self.state.constraints
        return DietaryProfile.of(Diet(c.diet) if c.diet else Diet.NONVEG, c.avoid_allergens)

    def _safe_in_chat(self, dish: dict[str, Any]) -> list[str]:
        facts = DishFacts(
            dish.get("dish_id") or dish["id"],
            dish["name"],
            VegType(dish["veg_type"]),
            dish["jain_friendly"],
            frozenset(dish["allergens"]),
        )
        return [v.message for v in decide(self._chat_profile(), facts).violations]

    def _unsafe_in_chat(self, found: dict[str, Any], spec: ConstraintSpec) -> dict[str, Any] | None:
        """The dish they named, when only something said in chat rules it out."""
        for restaurant in found["restaurants"]:
            for d in restaurant["suggested_dishes"]:
                named = spec.dish_query and matches_query(spec.dish_query, d["name"])
                if named and self._safe_in_chat(d):
                    return {**d, "id": d["dish_id"]}
        return None

    async def _search(self, spec: ConstraintSpec, **overrides: Any) -> dict[str, Any]:
        low, high = spec.spice_range
        args: dict[str, Any] = {
            "query": spec.restaurant or spec.dish_query,
            "cuisine": spec.cuisine or "",
            "veg_only": spec.diet in ("jain", "veg"),
            "max_price_inr": spec.max_total_inr,
            "min_spice": low,
            "max_spice": high,
            "max_eta_minutes": spec.max_eta_minutes,
            "open_now": True,
            "limit": 20,
            "dishes_per_restaurant": 25,
        }
        args.update(overrides)
        return await self.tools(
            "search_restaurants", **{k: v for k, v in args.items() if v not in ("", False)}
        )

    def _candidates(
        self, found: dict[str, Any], spec: ConstraintSpec, *, instead_of: str = ""
    ) -> list[Candidate]:
        out = []
        for r in found["restaurants"]:
            if spec.restaurant and not matches_query(spec.restaurant, r["name"]):
                continue
            for d in r["suggested_dishes"]:
                if spec.dish_query and not matches_query(spec.dish_query, d["name"]):
                    continue
                if self._safe_in_chat(d):
                    continue
                bonus = self.taste(d | {"cuisine": r["cuisine"]})
                if instead_of:
                    bonus += resemblance(instead_of, d["name"])
                if not spec.names_food and style(d["name"]) == "dessert":
                    bonus -= 1.5  # nobody means dessert by "dinner"
                if spec.spice == "spicy":
                    bonus += 0.2 * d["spice_level"]
                if spec.light:
                    bonus += 1.0 if r["cuisine"] == "Healthy" else -0.15 * d["spice_level"]
                out.append(
                    Candidate(
                        dish_id=d["dish_id"],
                        name=d["name"],
                        restaurant_id=r["restaurant_id"],
                        restaurant_name=r["name"],
                        price_inr=d["price_inr"],
                        rating=d["rating"],
                        spice_level=d["spice_level"],
                        distance_km=r["distance_km"],
                        eta_p50_minutes=d["eta_p50_minutes"],
                        allergens=tuple(d["allergens"]),
                        bonus=bonus,
                    )
                )
        return out

    def _show_options(self, plans: list[Plan], title: str) -> list[str]:
        cards = [
            {
                "dish_id": c.dish_id,
                "name": c.name,
                "restaurant_id": c.restaurant_id,
                "restaurant_name": c.restaurant_name,
                "quantity": q,
                "price_inr": c.price_inr,
                "estimated_total_paise": p.total_paise,
                "eta_p50_minutes": c.eta_p50_minutes,
                "spice_level": c.spice_level,
                "rating": c.rating,
                "allergens": list(c.allergens),
            }
            for p in plans
            for c, q in p.lines[:1]
        ]
        if cards:
            self.emit(Event(type="options", data={"title": title, "options": cards}))
        return [f"{c['name']} from {c['restaurant_name']}" for c in cards]

    def _top(self, pool: list[Candidate], units: int, limit: int | None) -> list[Plan]:
        """Up to three different dishes, best first, within budget when one is set."""
        plans: list[Plan] = []
        while pool and len(plans) < 3:
            plan = optimize(pool, units=units, max_total_inr=limit)
            if plan is None:
                break
            plans.append(plan)
            names = {base_name(c.name) for c, _ in plan.lines}
            pool = [c for c in pool if base_name(c.name) not in names]
        return plans

    async def _alternatives(self, spec: ConstraintSpec, avoid: str = "") -> list[str]:
        """Safe options when the exact request can't be met. Nothing goes in the cart."""
        wider = spec.model_copy(
            update={"dish_query": "", "restaurant": "", "max_eta_minutes": None}
        )
        found = await self._search(wider)
        wanted = spec.dish_query
        pool = [
            c
            for c in self._candidates(found, wider, instead_of=wanted)
            if not avoid or base_name(c.name) != avoid
        ]
        if not pool and spec.cuisine:
            wider = wider.model_copy(update={"cuisine": None})
            pool = self._candidates(await self._search(wider), wider, instead_of=wanted)
        plans = self._top(pool, spec.units, spec.max_total_inr)
        return self._show_options(plans, "Safe options for you")

    async def recheck_cart(self) -> Facts:
        """The person just named a new limit. Anything already chosen must meet it too."""
        cart = self.state.cart
        if cart.empty or not cart.restaurant_id:
            return {}
        menu = await self.tools("get_menu", restaurant_id=cart.restaurant_id)
        dishes = {d["id"]: d for d in menu["dishes"]}
        unsafe = [
            dishes[line.dish_id]
            for line in cart.lines
            if line.dish_id in dishes and self._safe_in_chat(dishes[line.dish_id])
        ]
        if not unsafe:
            return {}
        self.state.pending = None
        facts: Facts = {"blocked": []}
        for dish in unsafe:
            facts["blocked"] += self._blocked(dish)["blocked"]
            await self._set(dish["id"], 0)
        facts["taken_out_of_cart"] = [d["name"] for d in unsafe]
        if not self.state.cart.empty:
            return {**facts, **await self.preview()}
        name = base_name(unsafe[0]["name"])
        wanted = self.state.constraints.model_copy(update={"dish_query": name})
        facts["alternatives"] = await self._alternatives(wanted, name)
        return facts

    async def order(self, spec: ConstraintSpec) -> Facts:
        self.state.pending = None
        facts: Facts = {"asked_for": spec.model_dump(exclude_defaults=True)}
        found = await self._search(spec)
        pool = self._candidates(found, spec)

        # The budget is a promise; the time is a wish. Relax the time, and say so.
        if spec.max_eta_minutes and not optimize(
            pool, units=spec.units, max_total_inr=spec.max_total_inr
        ):
            relaxed = spec.model_copy(update={"max_eta_minutes": None})
            found = await self._search(relaxed)
            pool = self._candidates(found, relaxed)
            if pool:
                facts["eta_missed"] = {"wanted_minutes": spec.max_eta_minutes}

        if not pool:
            blocked = [
                {"dish": b["name"], "why": b["violations"][0]["message"], "dish_id": b["dish_id"]}
                for b in found["blocked_matches"]
                if not spec.dish_query or matches_query(spec.dish_query, b["name"])
            ]
            if blocked:
                self.emit(Event(type="blocked", data={"dishes": found["blocked_matches"]}))
                facts["blocked"] = blocked[:1]
            elif dish := self._unsafe_in_chat(found, spec):
                facts |= self._blocked({**dish, "verdict": {"violations": []}})
                blocked = facts["blocked"]
            elif spec.restaurant:
                facts["restaurant_not_found"] = spec.restaurant
            else:
                facts["nothing_found"] = True
            avoid = base_name(blocked[0]["dish"]) if blocked else ""
            facts["alternatives"] = await self._alternatives(spec, avoid)
            if spec.max_total_inr and not facts["alternatives"]:
                facts |= await self._over_budget(spec)
            return facts

        variety = bool(spec.party_size) and not spec.dish_query
        limit = spec.max_total_inr
        margin = 0
        for _ in range(2):
            plan = optimize(
                pool,
                units=spec.units,
                max_total_inr=limit - margin if limit else None,
                variety=variety,
            )
            if plan is None:
                break
            cart = await self._fill_cart(plan)
            excess = cart["pricing"]["total_paise"] - (limit or 0) * 100
            if not limit or excess <= 0:
                facts["chosen_because"] = self._reasons(plan, spec)
                return {**facts, **await self.preview()}
            margin += rupees(excess)  # our estimate was a little low: aim lower once

        return {**facts, **await self._over_budget(spec)}

    async def cheaper(self) -> Facts:
        """The same thing for less, or the closest thing for less. Keeps the quantity."""
        cart, wanted = self.state.cart, self.state.constraints
        was, name = cart.total_paise, base_name(cart.lines[0].name)
        units = min(sum(line.quantity for line in cart.lines), 20)
        same = wanted.model_copy(
            update={"dish_query": name, "cuisine": None, "restaurant": "", "spice": None}
        )
        for spec in (same, same.model_copy(update={"dish_query": ""})):
            limit = was // 100 - WORTH_SWITCHING_INR
            if limit <= 0:
                break
            found = await self._search(spec.model_copy(update={"max_total_inr": limit}))
            pool = self._candidates(found, spec, instead_of=name)
            plan = optimize(pool, units=units, max_total_inr=limit)
            if plan is None:
                continue
            await self._fill_cart(plan)
            saved = (was - self.state.cart.total_paise) // 100
            if saved > 0:
                return {
                    "instead_of": cart.lines[0].name,
                    "saves_inr": saved,
                    **await self.preview(),
                }
        return {"nothing_cheaper": True, **await self.preview()}

    async def _over_budget(self, spec: ConstraintSpec) -> Facts:
        """Nothing fits. Say so, and show the nearest price instead of a dead end."""
        any_price = spec.model_copy(update={"max_total_inr": None, "max_eta_minutes": None})
        pool = self._candidates(await self._search(any_price), any_price)
        facts: Facts = {"over_budget": {"their_budget_inr": spec.max_total_inr}}
        if not pool and spec.cuisine:
            facts = {"none_in_this_city": spec.cuisine}
            any_price = any_price.model_copy(update={"cuisine": None})
            pool = self._candidates(await self._search(any_price), any_price)
        if best := cheapest(pool, units=spec.units):
            facts["closest_option_total_inr"] = rupees(best.total_paise)
            facts["alternatives"] = self._show_options([best], "Closest to your budget")
        return facts

    @staticmethod
    def _reasons(plan: Plan, spec: ConstraintSpec) -> list[str]:
        top = plan.lines[0][0]
        reasons = [f"rated {top.rating} out of 5"]
        if spec.spice == "spicy":
            reasons.append(f"spice level {top.spice_level} of 5")
        if spec.max_total_inr:
            reasons.append(f"within their budget of ₹{spec.max_total_inr} including all fees")
        if spec.max_eta_minutes and top.eta_p50_minutes <= spec.max_eta_minutes:
            reasons.append(f"should arrive within {spec.max_eta_minutes} minutes")
        if spec.light:
            reasons.append("on the lighter side")
        return reasons

    async def _fill_cart(self, plan: Plan) -> dict[str, Any]:
        """Replace the cart with the plan. Each add is checked again by the server."""
        cart: dict[str, Any] = {}
        for i, (dish, quantity) in enumerate(plan.lines):
            clear = True if i == 0 else None
            cart = await self.tools(
                "add_to_cart", dish_id=dish.dish_id, quantity=quantity, clear_first=clear
            )
        self.adopt_cart(cart)
        self.state.last_touched_dish = plan.lines[-1][0].dish_id
        return cart

    # ---------------------------------------------------------------- editing

    async def edit(self, edit: CartEdit, spec: ConstraintSpec, spice_change: Any) -> Facts:
        self.state.pending = None
        cart = self.state.cart
        done: Facts = {}
        if edit.action == "clear":
            for line in cart.lines:
                self.adopt_cart(
                    await self.tools("add_to_cart", dish_id=line.dish_id, quantity=0, mode="set")
                )
            return {"cleared": True, **await self.preview()}
        if edit.action == "remove" and edit.line:
            done["removed"] = edit.line.name
            await self._set(edit.line.dish_id, 0)
        elif edit.action == "set" and edit.line:
            done["changed"] = f"{edit.line.name} to {edit.quantity}"
            await self._set(edit.line.dish_id, edit.quantity)
        elif edit.action in ("swap", "add") and cart.restaurant_id:
            menu = await self.tools("get_menu", restaurant_id=cart.restaurant_id)
            changed = await self._swap_or_add(edit, spec, spice_change, menu)
            if "alternatives" in changed or "blocked" in changed:
                return {**changed, **await self.preview()}
            done.update(changed)
        return {**done, **await self.preview()}

    async def _set(self, dish_id: str, quantity: int) -> None:
        self.adopt_cart(
            await self.tools("add_to_cart", dish_id=dish_id, quantity=quantity, mode="set")
        )
        self.state.last_touched_dish = dish_id if quantity else None

    async def _swap_or_add(
        self, edit: CartEdit, spec: ConstraintSpec, spice_change: Any, menu: dict[str, Any]
    ) -> Facts:
        place = menu["name"]
        dishes = [d for d in menu["dishes"] if not self._safe_in_chat(d)]
        if edit.action == "add":
            named = [d for d in menu["dishes"] if matches_query(spec.dish_query, d["name"])]
            safe = [d for d in named if d["verdict"]["allowed"] and not self._safe_in_chat(d)]
            if not spec.dish_query or not named:
                return {"not_on_menu": spec.dish_query or "that", "restaurant": place,
                        "alternatives": []}  # fmt: skip
            if not safe:
                return self._blocked(named[0])
            best = max(safe, key=lambda d: d["rating"])
            cart = await self.tools("add_to_cart", dish_id=best["id"], quantity=edit.quantity)
            self.adopt_cart(cart)
            self.state.last_touched_dish = best["id"]
            return {"added": f"{edit.quantity} x {best['name']}"}

        assert edit.line is not None
        current = next(d for d in menu["dishes"] if d["id"] == edit.line.dish_id)
        found = substitute(current, dishes, spice_change=spice_change, wanted=spec.dish_query)
        if found is None:
            return {"no_swap_available_at": place, "kept": edit.line.name, "alternatives": []}
        await self.tools("add_to_cart", dish_id=found["id"], quantity=edit.quantity)
        await self._set(edit.line.dish_id, 0)
        self.state.last_touched_dish = found["id"]
        return {
            "swapped": {"from": edit.line.name, "to": found["name"]},
            "spice_level_change": [current["spice_level"], found["spice_level"]],
        }

    def _blocked(self, dish: dict[str, Any]) -> Facts:
        violations = dish["verdict"]["violations"] or [
            {"code": "CHAT_LIMIT", "rule": "chat", "message": m} for m in self._safe_in_chat(dish)
        ]
        card = {"dish_id": dish["id"], "name": dish["name"], "violations": violations}
        self.emit(Event(type="blocked", data={"dishes": [card]}))
        return {"blocked": [{"dish": dish["name"], "why": violations[0]["message"]}]}
