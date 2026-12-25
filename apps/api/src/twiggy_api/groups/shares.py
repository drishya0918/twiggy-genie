"""Who owes what. Pure and exact: shares are whole paise and always add up to the total."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Claim:
    """One person, and the dish chosen for them. None if they joined after the choosing."""

    name: str
    dish_id: str | None


@dataclass(frozen=True)
class Share:
    name: str
    dish_id: str | None
    items_paise: int
    fees_and_taxes_paise: int

    @property
    def total_paise(self) -> int:
        return self.items_paise + self.fees_and_taxes_paise


def allot(amount: int, weights: Sequence[int]) -> list[int]:
    """Split `amount` in proportion to `weights`, giving the odd paise to whoever rounding
    cut most (the largest-remainder method). Equal parts when every weight is zero."""
    if not weights:
        return []
    if not any(weights):
        weights = [1] * len(weights)
    whole = sum(weights)
    parts = [amount * w // whole for w in weights]
    cut_most = sorted(range(len(weights)), key=lambda i: (-(amount * weights[i] % whole), i))
    for i in cut_most[: amount - sum(parts)]:
        parts[i] += 1
    return parts


def split_bill(
    claims: Sequence[Claim], lines: Sequence[tuple[str, int, int]], total_paise: int
) -> list[Share]:
    """`lines` are (dish_id, quantity, unit price in rupees).

    Each person pays for their own dish. Anything the host added on top is shared equally.
    Fees and taxes follow what each person's food cost.
    """
    price = {dish: unit * 100 for dish, _, unit in lines}
    left = Counter({dish: quantity for dish, quantity, _ in lines})
    own = []
    for claim in claims:
        mine = 0
        if claim.dish_id and left[claim.dish_id] > 0:
            left[claim.dish_id] -= 1
            mine = price[claim.dish_id]
        own.append(mine)
    eating = [i for i, c in enumerate(claims) if c.dish_id]
    if not eating:
        return []
    extra = sum(price[dish] * n for dish, n in left.items())
    for i, part in zip(eating, allot(extra, [0] * len(eating)), strict=True):
        own[i] += part
    fees = allot(total_paise - sum(own), own)
    return [
        Share(c.name, c.dish_id, items, fee)
        for c, items, fee in zip(claims, own, fees, strict=True)
    ]
