from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StrictInt

from twiggy_api.commerce.hours import OpenStatus
from twiggy_api.commerce.menu import Verdict
from twiggy_api.commerce.pricing import PriceBreakdown
from twiggy_api.db.models import VegType


class AddItem(BaseModel):
    dish_id: str
    quantity: StrictInt = 1


class SetQuantity(BaseModel):
    quantity: StrictInt


class CartRestaurant(BaseModel):
    id: str
    name: str
    open_status: OpenStatus


class CartLine(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price_inr: int
    line_total_paise: int
    veg_type: VegType
    allergens: list[str]
    verdict: Verdict


class CartView(BaseModel):
    id: UUID
    version: int
    restaurant: CartRestaurant | None
    items: list[CartLine]
    pricing: PriceBreakdown
    budget_inr: int | None
    over_budget: bool
    item_count: int
    blocked_items: list[str]


class CartEventView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    seq: int
    type: str
    payload: dict[str, object]
    actor: str
    created_at: datetime


class ItemSnapshot(BaseModel):
    dish_id: str
    quantity: int
    unit_price_inr: int
    position: int


class CartChange(BaseModel):
    dish_id: str | None = None
    before_qty: int | None = None
    after_qty: int | None = None
    before_items: list[ItemSnapshot]
    after_items: list[ItemSnapshot]
    reverted_seq: int | None = None
