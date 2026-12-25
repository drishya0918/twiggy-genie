"""Sends scheduled orders to the restaurant when their time comes.

Reading an order already moves it on, so nothing depends on this loop for correctness. It is
here so that an order goes out, or is cancelled with a reason, even if nobody is looking.
"""

from __future__ import annotations

import asyncio
import logging

from sqlalchemy import select

from twiggy_api.db.models import Order, OrderStatus
from twiggy_api.mcp_server.context import tool_session as short_session
from twiggy_api.orders import service

logger = logging.getLogger(__name__)
CHECK_SECONDS = 10.0
BATCH = 50


async def release_due() -> int:
    """Handle every order whose time has come. Each gets its own transaction, so one that
    fails can't hold up the rest, and `skip_locked` makes several processes safe."""
    now = service.utcnow()
    waiting = (Order.status == OrderStatus.SCHEDULED, Order.scheduled_for <= now)
    async with short_session() as session:
        found = await session.scalars(
            select(Order.id).where(*waiting).order_by(Order.scheduled_for).limit(BATCH)
        )
        ids = list(found)
    done = 0
    for order_id in ids:
        try:
            async with short_session() as session:
                order = await session.scalar(
                    select(Order)
                    .where(Order.id == order_id, *waiting)
                    .with_for_update(skip_locked=True)
                )
                if order is not None:
                    await service.advance(session, order, now)
                    done += 1
        except Exception:
            logger.exception("Couldn't release a scheduled order")
    return done


async def run_forever() -> None:
    while True:
        try:
            await release_due()
        except Exception:  # a database blip must not end the loop
            logger.exception("Couldn't look for scheduled orders")
        await asyncio.sleep(CHECK_SECONDS)
