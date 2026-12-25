"""Live order tracking over Server-Sent Events.

Status depends on elapsed time, so reading the order is what moves it on. The stream reads
it every couple of seconds in its own short transaction, sends it when something the
customer sees has changed, and ends once the order is delivered or cancelled.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable

from twiggy_api.db.models import OrderStatus, User
from twiggy_api.mcp_server.context import tool_session as short_session
from twiggy_api.orders import service
from twiggy_api.orders.schemas import OrderView

POLL_SECONDS = 2.0
SCHEDULED_POLL_SECONDS = 10.0
KEEP_ALIVE_EVERY = 5  # polls without news
FINAL = (OrderStatus.DELIVERED, OrderStatus.CANCELLED)

Read = Callable[[], Awaitable[OrderView]]


def reader(user: User, order_id: uuid.UUID) -> Read:
    async def read() -> OrderView:
        async with short_session() as session:
            return await service.track_order(session, user, order_id)

    return read


async def order_events(first: OrderView, read: Read, *, wait: float) -> AsyncIterator[str]:
    order, sent, quiet = first, None, 0
    while True:
        seen = (order.status, order.minutes_remaining_p50, order.can_cancel)
        if seen != sent:
            sent, quiet = seen, 0
            yield f"event: order\ndata: {order.model_dump_json()}\n\n"
        else:
            quiet += 1
            if quiet % KEEP_ALIVE_EVERY == 0:
                yield ": keep-alive\n\n"
        if order.status in FINAL:
            return
        # An order for tomorrow needs no close watching.
        resting = order.status is OrderStatus.SCHEDULED
        await asyncio.sleep(max(wait, SCHEDULED_POLL_SECONDS) if resting else wait)
        order = await read()
