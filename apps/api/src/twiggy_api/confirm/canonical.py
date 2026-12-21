"""Canonical cart hashing.

The hash covers everything a person agrees to when they say "yes": who, which restaurant,
which dishes at which prices and quantities, the total, and where it's delivered. Change any
of them after preview (including the address, a classic injection target) and the
confirmation no longer matches.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class CartLine:
    dish_id: str
    quantity: int
    unit_price_inr: int


@dataclass(frozen=True)
class CartSnapshot:
    user_id: uuid.UUID
    restaurant_id: str
    lines: Sequence[CartLine]
    total_paise: int
    delivery_line: str
    delivery_lat: float
    delivery_lng: float


def canonical_bytes(s: CartSnapshot) -> bytes:
    doc = {
        "v": 1,
        "user": str(s.user_id),
        "restaurant": s.restaurant_id,
        # Sorted and merged so line order and duplicate rows can't change the hash.
        "items": sorted([ln.dish_id, ln.quantity, ln.unit_price_inr] for ln in _merge(s.lines)),
        "total_paise": s.total_paise,
        "address": {
            "line": " ".join(s.delivery_line.split()),
            "lat": round(s.delivery_lat, 5),
            "lng": round(s.delivery_lng, 5),
        },
    }
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def cart_hash(s: CartSnapshot) -> str:
    return hashlib.sha256(canonical_bytes(s)).hexdigest()


def _merge(lines: Sequence[CartLine]) -> list[CartLine]:
    merged: dict[tuple[str, int], int] = {}
    for ln in lines:
        key = (ln.dish_id, ln.unit_price_inr)
        merged[key] = merged.get(key, 0) + ln.quantity
    return [CartLine(d, q, p) for (d, p), q in merged.items() if q > 0]
