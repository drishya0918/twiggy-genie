from __future__ import annotations

import uuid

from fastapi import APIRouter, status
from fastapi.responses import StreamingResponse

from twiggy_api.auth.deps import CurrentUser, SessionDep
from twiggy_api.orders import service
from twiggy_api.orders.schemas import OrderPreview, OrderView, PlaceOrderIn, ScheduleOrderIn
from twiggy_api.orders.stream import POLL_SECONDS, order_events, reader

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("/preview")
async def preview(user: CurrentUser, session: SessionDep) -> OrderPreview:
    return await service.preview_order(session, user)


@router.post("", status_code=status.HTTP_201_CREATED)
async def place(body: PlaceOrderIn, user: CurrentUser, session: SessionDep) -> OrderView:
    return await service.place_order(
        session, user, body.confirmation_id, step_up_ack=body.step_up_ack
    )


@router.post("/schedule", status_code=status.HTTP_201_CREATED)
async def schedule(body: ScheduleOrderIn, user: CurrentUser, session: SessionDep) -> OrderView:
    return await service.place_order(
        session, user, body.confirmation_id, step_up_ack=body.step_up_ack, place_at=body.place_at
    )


@router.get("")
async def orders(user: CurrentUser, session: SessionDep) -> list[OrderView]:
    return await service.list_orders(session, user)


@router.get("/{order_id}")
async def track(order_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> OrderView:
    return await service.track_order(session, user, order_id)


@router.get("/{order_id}/stream")
async def stream(order_id: uuid.UUID, user: CurrentUser) -> StreamingResponse:
    """Every change to one order, as it happens. 404s before streaming if it isn't yours."""
    read = reader(user, order_id)
    events = order_events(await read(), read, wait=POLL_SECONDS)
    headers = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}
    return StreamingResponse(events, media_type="text/event-stream", headers=headers)


@router.post("/{order_id}/cancel")
async def cancel(order_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> OrderView:
    return await service.cancel_order(session, user, order_id)
