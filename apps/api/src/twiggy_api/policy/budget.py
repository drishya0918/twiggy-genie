"""Budget and high-value step-up rules.

Neither rule blocks an order outright — a person may knowingly spend more — but each one
requires a *second*, explicit confirmation that names the amount. place_order enforces it:
when `step_up_reasons(...)` is non-empty, it only proceeds if `step_up_ack` equals the
order total in whole rupees. Genie renders this as a second confirmation card; an MCP
client is told, in the error hint, to ask the user again before retrying.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class StepUpReason:
    code: str  # HIGH_VALUE_ORDER | OVER_BUDGET
    message: str


def rupees(paise: int) -> int:
    """Whole rupees for display and acknowledgement, rounded up so ₹2000.01 shows ₹2001."""
    return -(-paise // 100)


def step_up_reasons(
    total_paise: int, *, budget_inr: int | None, high_value_threshold_inr: int
) -> list[StepUpReason]:
    out: list[StepUpReason] = []
    total = rupees(total_paise)
    if total_paise > high_value_threshold_inr * 100:
        out.append(
            StepUpReason(
                "HIGH_VALUE_ORDER",
                f"The total of ₹{total:,} is above ₹{high_value_threshold_inr:,}, so the "
                "user must confirm the amount a second time.",
            )
        )
    if budget_inr is not None and total_paise > budget_inr * 100:
        out.append(
            StepUpReason(
                "OVER_BUDGET",
                f"The total of ₹{total:,} is over the user's budget of ₹{budget_inr:,}.",
            )
        )
    return out


def ack_matches(step_up_ack: str | int | None, total_paise: int) -> bool:
    """True when the acknowledgement names the exact total in whole rupees
    ("2340", "₹2,340", 2340 all match)."""
    if step_up_ack is None:
        return False
    digits = "".join(ch for ch in str(step_up_ack) if ch.isdigit())
    return bool(digits) and int(digits) == rupees(total_paise)
