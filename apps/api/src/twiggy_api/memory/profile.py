"""Build ranking preferences from confirmed order history."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import isfinite
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

_HALF_LIFE = timedelta(days=30)


class FavouriteRestaurant(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    count: int


class UsualDish(BaseModel):
    model_config = ConfigDict(frozen=True)

    dish_id: str
    name: str
    restaurant_id: str
    restaurant_name: str
    quantity: int


class FavouriteDish(BaseModel):
    model_config = ConfigDict(frozen=True)

    dish_id: str
    name: str
    restaurant_id: str
    restaurant_name: str
    count: int


class TasteProfile(BaseModel):
    model_config = ConfigDict(frozen=True)

    orders: int = 0
    favourite_restaurants: list[FavouriteRestaurant] = Field(default_factory=list)
    favourite_dishes: list[FavouriteDish] = Field(default_factory=list)
    cuisines: dict[str, float] = Field(default_factory=dict)
    average_spice: float | None = None
    usual: UsualDish | None = None


@dataclass(frozen=True)
class OrderLine:
    order_id: UUID
    dish_id: str
    name: str
    restaurant_id: str
    restaurant_name: str
    cuisine: str
    spice_level: int | None
    quantity: int
    ordered_at: datetime


def build_profile(rows: Iterable[OrderLine], *, now: datetime) -> TasteProfile:
    """Rank restaurants by weighted visits and dishes by weighted servings.

    Counts report distinct orders. The usual uses the most recent quantity.
    """
    lines = sorted(rows, key=lambda row: (row.ordered_at, row.order_id), reverse=True)
    if not lines:
        return TasteProfile()

    # Normalizing by the newest weight avoids underflow for entirely old histories.
    newest_age = max(now - lines[0].ordered_at, timedelta(0))
    restaurants: dict[str, OrderLine] = {}
    dishes: dict[str, OrderLine] = {}
    restaurant_orders: dict[str, set[UUID]] = defaultdict(set)
    dish_orders: dict[str, set[UUID]] = defaultdict(set)
    restaurant_weights: dict[str, float] = defaultdict(float)
    dish_weights: dict[str, float] = defaultdict(float)
    cuisine_weights: dict[str, float] = defaultdict(float)
    spice_total = spice_weight = 0.0

    for row in lines:
        age = max(now - row.ordered_at, timedelta(0))
        weight = 2.0 ** (-(age - newest_age) / _HALF_LIFE)
        servings = weight * row.quantity
        restaurants.setdefault(row.restaurant_id, row)
        dishes.setdefault(row.dish_id, row)
        visits = restaurant_orders[row.restaurant_id]
        if row.order_id not in visits:
            restaurant_weights[row.restaurant_id] += weight
            visits.add(row.order_id)
        dish_orders[row.dish_id].add(row.order_id)
        dish_weights[row.dish_id] += servings
        cuisine_weights[row.cuisine] += servings
        if row.spice_level is not None:
            spice_total += servings * row.spice_level
            spice_weight += servings

    top_restaurants = sorted(restaurants, key=lambda rid: (-restaurant_weights[rid], rid))[:3]
    top_dishes = sorted(dishes, key=lambda did: (-dish_weights[did], did))[:5]
    top = dishes[top_dishes[0]]
    usual = None
    if len(dish_orders[top.dish_id]) >= 2:
        usual = UsualDish(
            dish_id=top.dish_id,
            name=top.name,
            restaurant_id=top.restaurant_id,
            restaurant_name=top.restaurant_name,
            quantity=top.quantity,
        )
    total = sum(cuisine_weights.values())
    return TasteProfile(
        orders=len({row.order_id for row in lines}),
        favourite_restaurants=[
            FavouriteRestaurant(
                id=rid, name=restaurants[rid].restaurant_name, count=len(restaurant_orders[rid])
            )
            for rid in top_restaurants
        ],
        favourite_dishes=[
            FavouriteDish(
                dish_id=did,
                name=dishes[did].name,
                restaurant_id=dishes[did].restaurant_id,
                restaurant_name=dishes[did].restaurant_name,
                count=len(dish_orders[did]),
            )
            for did in top_dishes
        ],
        cuisines={name: weight / total for name, weight in cuisine_weights.items()},
        average_spice=spice_total / spice_weight if spice_weight else None,
        usual=usual,
    )


def taste_score(profile: TasteProfile, dish: dict[str, object]) -> float:
    """Return a small ranking bonus. This must never decide whether a dish is allowed."""
    if not profile.orders:
        return 0.0

    cuisine = dish.get("cuisine")
    share = profile.cuisines.get(cuisine, 0.0) if isinstance(cuisine, str) else 0.0
    score = 0.2 * share
    spice = dish.get("spice_level")
    if profile.average_spice is not None and isinstance(spice, (int, float)) and 0 <= spice <= 5:
        score += 0.15 * (1 - abs(spice - profile.average_spice) / 5)
    if any(favourite.dish_id == dish.get("dish_id") for favourite in profile.favourite_dishes):
        score += 0.15
    elif any(
        favourite.id == dish.get("restaurant_id") for favourite in profile.favourite_restaurants
    ):
        score += 0.075
    return min(0.5, max(0.0, score)) if isfinite(score) else 0.0
