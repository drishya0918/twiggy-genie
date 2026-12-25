from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from twiggy_api.cart.schemas import CartLine
from twiggy_api.commerce.eta import EtaEstimate
from twiggy_api.commerce.pricing import PriceBreakdown
from twiggy_api.db.models import OrderStatus


class DeliveryAddress(BaseModel):
    line: str
    city: str
    lat: float
    lng: float


class StepUp(BaseModel):
    code: str
    message: str


class ShareOut(BaseModel):
    """One person's part of a group order."""

    name: str
    dish: str | None
    items_paise: int
    fees_and_taxes_paise: int
    total_paise: int


class OrderPreview(BaseModel):
    confirmation_id: str = Field(description="Pass to place_order after the user says yes.")
    expires_at: datetime
    restaurant_id: str
    restaurant_name: str
    items: list[CartLine]
    pricing: PriceBreakdown
    total_display: str
    deliver_to: DeliveryAddress
    eta: EtaEstimate
    step_up_required: bool = Field(
        description="True when the user must confirm the amount a second time."
    )
    step_up_reasons: list[StepUp]
    shares: list[ShareOut] = Field(
        default_factory=list, description="Group orders only: what each person owes."
    )
    next_step: str


class PlaceOrderIn(BaseModel):
    confirmation_id: str = Field(min_length=1, max_length=1024)
    step_up_ack: str | None = Field(default=None, max_length=32)


class ScheduleOrderIn(PlaceOrderIn):
    place_at: datetime


class OrderEventOut(BaseModel):
    status: OrderStatus
    at: datetime
    note: str | None


class OrderItemOut(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price_inr: int


class OrderView(BaseModel):
    order_id: uuid.UUID
    status: OrderStatus
    restaurant_id: str
    restaurant_name: str
    items: list[OrderItemOut]
    total_paise: int
    total_display: str
    deliver_to: str
    placed_at: datetime
    scheduled_for: datetime | None = None
    eta_p50_minutes: int
    eta_p90_minutes: int
    minutes_remaining_p50: int
    minutes_remaining_p90: int
    can_cancel: bool
    timeline: list[OrderEventOut]
    shares: list[ShareOut] = Field(default_factory=list)
