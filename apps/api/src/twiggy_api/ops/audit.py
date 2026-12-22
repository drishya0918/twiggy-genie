"""Write MCP audit events with sanitized tool arguments."""

from __future__ import annotations

import re
import uuid
from collections.abc import Mapping
from contextlib import suppress
from typing import Literal

from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from twiggy_api.db.models import AuditEvent, User

AuditOutcome = Literal["ok", "refused", "error"]


def audit_details(arguments: Mapping[str, object]) -> dict[str, object]:
    details: dict[str, object] = {}
    for name, pattern in (("dish_id", r"[Dd][0-9]{4}"), ("restaurant_id", r"[Rr][0-9]{3}")):
        value = arguments.get(name)
        if isinstance(value, str) and re.fullmatch(pattern, value.strip()):
            details[name] = value.strip().upper()

    quantity = arguments.get("quantity")
    if type(quantity) is int and 0 <= quantity <= 20:
        details["quantity"] = quantity
    mode = arguments.get("mode")
    if mode in ("add", "set"):
        details["mode"] = mode

    order_id = arguments.get("order_id")
    if isinstance(order_id, str):
        with suppress(ValueError):
            details["order_id"] = str(uuid.UUID(order_id.strip()))
    return details


async def write_audit_event(
    factory: async_sessionmaker[AsyncSession],
    *,
    subject: str | None,
    action: str,
    outcome: AuditOutcome,
    code: str | None,
    duration_ms: int,
    arguments: Mapping[str, object],
) -> None:
    user_id = uuid.UUID(subject) if subject is not None else None
    # The verified user may have been deleted before the tool ran.
    existing_user = select(User.id).where(User.id == user_id).scalar_subquery()
    async with factory.begin() as session:
        await session.execute(
            insert(AuditEvent).values(
                user_id=existing_user,
                action=action,
                outcome=outcome,
                code=code,
                duration_ms=duration_ms,
                details=audit_details(arguments),
            )
        )
