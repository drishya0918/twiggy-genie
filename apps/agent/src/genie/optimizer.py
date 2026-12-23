"""Pick the best cart with CP-SAT.

Hard limits: exactly the portions asked for, one restaurant, and the *final* total (items,
packaging, delivery, platform fee and GST) within budget. "Under ₹300" means what the
person pays, not the menu price. The fee rules aren't linear (delivery is free from ₹599),
so the affordable subtotals are computed with the server's own pricing function and handed
to the solver as a domain; the two can't drift apart.

The objective is taste: rating, how well the dish matches, and spice fit.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field

from ortools.sat.python import cp_model

from twiggy_api.commerce.pricing import price_cart

SOLVER_SECONDS = 0.4
MAX_PER_DISH = 20


@dataclass(frozen=True)
class Candidate:
    dish_id: str
    name: str
    restaurant_id: str
    restaurant_name: str
    price_inr: int
    rating: float
    spice_level: int
    distance_km: float
    eta_p50_minutes: int
    allergens: tuple[str, ...] = ()
    bonus: float = 0.0  # match quality and taste, roughly 0 to 2


@dataclass(frozen=True)
class Plan:
    lines: tuple[tuple[Candidate, int], ...]
    total_paise: int
    solver: str
    restaurant_id: str = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "restaurant_id", self.lines[0][0].restaurant_id)


def total_paise(lines: Sequence[tuple[Candidate, int]]) -> int:
    distance = lines[0][0].distance_km
    return price_cart([(c.price_inr, q) for c, q in lines], distance_km=distance).total_paise


def _score(c: Candidate) -> int:
    return round(100 * (c.rating + c.bonus))


def _affordable(units: int, distance_km: float, low: int, high: int, budget: int) -> list[int]:
    """Item subtotals in rupees whose final total fits the budget. Fees depend only on the
    subtotal, the number of portions and the distance, so one line stands in for the cart."""
    fits = []
    for subtotal in range(low, high + 1):
        items = [(0, units - 1), (subtotal, 1)] if units > 1 else [(subtotal, 1)]
        if price_cart(items, distance_km=distance_km).total_paise <= budget * 100:
            fits.append(subtotal)
    return fits


def optimize(
    candidates: Sequence[Candidate],
    *,
    units: int,
    max_total_inr: int | None,
    variety: bool = False,
) -> Plan | None:
    """The best cart, or None when nothing fits. `variety` spreads a group order over at
    least two dishes when the restaurant has them."""
    pools: dict[str, list[Candidate]] = defaultdict(list)
    for c in candidates:
        pools[c.restaurant_id].append(c)
    if not pools:
        return None

    model = cp_model.CpModel()
    chosen: dict[str, cp_model.IntVar] = {}
    quantity: dict[str, cp_model.IntVar] = {}
    objective: list[cp_model.LinearExprT] = []
    for rid, pool in pools.items():
        pick = chosen[rid] = model.new_bool_var(f"r_{rid}")
        cap = min(units, MAX_PER_DISH)
        if variety and units > 1 and len(pool) > 1:
            cap = max(1, (units + 1) // 2)
        elif variety and units > 1:
            objective.append(-100 * pick)  # one dish for the whole group: a point worse
        for c in pool:
            q = quantity[c.dish_id] = model.new_int_var(0, cap, c.dish_id)
            objective.append(_score(c) * q)
        qs = [quantity[c.dish_id] for c in pool]
        model.add(sum(qs) == units * pick)
        if max_total_inr is not None:
            prices = [c.price_inr for c in pool]
            low, high = min(prices) * units, max(prices) * units
            fits = _affordable(
                units, pool[0].distance_km, low, min(high, max_total_inr), max_total_inr
            )
            if not fits:
                model.add(pick == 0)
                continue
            subtotal = sum(c.price_inr * quantity[c.dish_id] for c in pool)
            domain = cp_model.Domain.from_values(fits)
            model.add_linear_expression_in_domain(subtotal, domain).only_enforce_if(pick)
    model.add(sum(chosen.values()) == 1)
    model.maximize(sum(objective))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = SOLVER_SECONDS
    solver.parameters.num_workers = 1  # the host has a quarter of a CPU
    solver.parameters.random_seed = 7
    status = solver.solve(model)
    if status == cp_model.INFEASIBLE:
        return None
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return greedy(candidates, units=units, max_total_inr=max_total_inr)
    lines = tuple(
        (c, solver.value(quantity[c.dish_id]))
        for c in candidates
        if solver.value(quantity[c.dish_id])
    )
    return Plan(lines, total_paise(lines), "cp-sat")


def greedy(
    candidates: Sequence[Candidate], *, units: int, max_total_inr: int | None
) -> Plan | None:
    """Fallback when the solver runs out of time: the best single dish that fits."""
    for c in sorted(candidates, key=_score, reverse=True):
        lines = ((c, units),)
        total = total_paise(lines)
        if max_total_inr is None or total <= max_total_inr * 100:
            return Plan(lines, total, "greedy")
    return None


def cheapest(candidates: Sequence[Candidate], *, units: int) -> Plan | None:
    """The lowest total for this many portions: what to tell someone whose budget is too low."""
    plans = (((c, units),) for c in candidates)
    best = min(plans, key=total_paise, default=None)
    return Plan(best, total_paise(best), "cheapest") if best else None
