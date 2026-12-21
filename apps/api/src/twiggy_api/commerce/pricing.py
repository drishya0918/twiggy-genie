"""Calculate cart prices in integer paise."""

from collections.abc import Sequence
from decimal import ROUND_CEILING, Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict


class PriceLine(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: str
    label: str
    amount_paise: int


class PriceBreakdown(BaseModel):
    model_config = ConfigDict(frozen=True)

    items_subtotal_paise: int
    lines: list[PriceLine]
    fees_paise: int
    taxes_paise: int
    total_paise: int
    currency: Literal["INR"] = "INR"

    def as_rupees_display(self) -> dict[str, str]:
        amounts = {line.code: line.amount_paise for line in self.lines}
        amounts.update(
            items_subtotal=self.items_subtotal_paise,
            fees=self.fees_paise,
            taxes=self.taxes_paise,
            total=self.total_paise,
        )
        return {code: f"₹{paise // 100}.{paise % 100:02d}" for code, paise in amounts.items()}


def price_cart(items: Sequence[tuple[int, int]], *, distance_km: float) -> PriceBreakdown:
    if not items:
        return PriceBreakdown(
            items_subtotal_paise=0, lines=[], fees_paise=0, taxes_paise=0, total_paise=0
        )

    subtotal = sum(price * quantity * 100 for price, quantity in items)
    packaging = min(500 * sum(quantity for _, quantity in items), 4000)
    free_delivery = subtotal >= 59_900
    delivery = 0
    if not free_delivery:
        half_km = int((Decimal(str(distance_km)) * 2).to_integral_value(rounding=ROUND_CEILING))
        delivery = min(2500 + 400 * max(0, half_km - 6), 9000)
    platform = 500
    gst_food = ((subtotal + packaging) * 5 + 50) // 100
    gst_fees = ((delivery + platform) * 18 + 50) // 100
    fees = packaging + delivery + platform
    taxes = gst_food + gst_fees

    lines = [
        PriceLine(code="items", label="Items subtotal", amount_paise=subtotal),
        PriceLine(code="packaging", label="Packaging", amount_paise=packaging),
        PriceLine(
            code="delivery",
            label="Delivery (free over ₹599)" if free_delivery else "Delivery",
            amount_paise=delivery,
        ),
        PriceLine(code="platform", label="Platform fee", amount_paise=platform),
        PriceLine(code="gst_food", label="GST on items and packaging", amount_paise=gst_food),
        PriceLine(code="gst_fees", label="GST on delivery and platform", amount_paise=gst_fees),
    ]
    return PriceBreakdown(
        items_subtotal_paise=subtotal,
        lines=lines,
        fees_paise=fees,
        taxes_paise=taxes,
        total_paise=subtotal + fees + taxes,
    )
