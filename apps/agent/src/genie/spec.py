"""ConstraintSpec: what the user asked for, typed.

A spec can only *tighten* the stored profile. It is applied on top of the server's policy
verdicts, never instead of them, so nothing said in chat can unlock an unsafe dish.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Cuisine = Literal[
    "South Indian",
    "Chinese",
    "Street Food",
    "Healthy",
    "North Indian",
    "Seafood",
    "Biryani",
    "Desserts",
]
Spice = Literal["mild", "medium", "spicy"]
DietWord = Literal["jain", "veg", "egg", "nonveg"]
SPICE_RANGE: dict[str, tuple[int | None, int | None]] = {
    "mild": (None, 2),
    "medium": (2, 3),
    "spicy": (3, None),
}


class ConstraintSpec(BaseModel):
    dish_query: str = ""
    restaurant: str = ""
    cuisine: Cuisine | None = None
    diet: DietWord | None = None
    avoid_allergens: list[str] = Field(default_factory=list)
    max_total_inr: int | None = Field(default=None, gt=0, le=100_000)
    max_eta_minutes: int | None = Field(default=None, gt=0, le=600)
    spice: Spice | None = None
    quantity: int | None = Field(default=None, ge=1, le=20)
    party_size: int | None = Field(default=None, ge=1, le=20)
    light: bool = False

    @property
    def names_food(self) -> bool:
        return bool(self.dish_query or self.restaurant or self.cuisine)

    @property
    def units(self) -> int:
        return self.quantity or self.party_size or 1

    @property
    def spice_range(self) -> tuple[int | None, int | None]:
        return SPICE_RANGE[self.spice] if self.spice else (None, None)
