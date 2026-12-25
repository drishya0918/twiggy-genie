"""POST /api/genie/chat: one turn, streamed as Server-Sent Events.

The turn runs in its own task. If the browser disconnects, the turn still finishes and
saves, so an order can never be placed without Genie remembering it.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager
from functools import lru_cache
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import StreamingResponse
from openai import AsyncOpenAI
from opentelemetry import trace
from opentelemetry.context import Context
from pydantic import AwareDatetime, BaseModel, Field, model_validator

from genie.events import Event
from genie.graph import Deps, run_turn
from genie.llm import LLM, OpenAICompatible, Usage, connect
from genie.mcp_client import RawCaller, mcp_caller
from genie.quarantine import Quarantine
from genie.state import Message
from twiggy_api.auth.deps import CurrentUser, bearer_token
from twiggy_api.config import get_settings
from twiggy_api.errors import ApiError
from twiggy_api.genie_api import ledger, store

router = APIRouter(prefix="/api/genie", tags=["genie"])
logger = logging.getLogger(__name__)
HEARTBEAT_SECONDS = 10.0

OnUsage = Callable[[Usage], None]
ModelFactory = Callable[[OnUsage], tuple[LLM, LLM]]
Connect = Callable[[str], AbstractAsyncContextManager[RawCaller]]


@lru_cache
def _client() -> AsyncOpenAI:
    s = get_settings()
    return connect(s.llm_base_url, s.llm_api_key.get_secret_value())


def get_models() -> ModelFactory:
    """The planner model and the separate quarantine model. Tests override this."""
    s = get_settings()
    if not s.llm_api_key.get_secret_value():
        raise resting("Genie's chat isn't set up on this server.")

    def build(on_usage: OnUsage) -> tuple[LLM, LLM]:
        client, backup = _client(), s.llm_backup_model
        return (
            OpenAICompatible(client=client, model=s.llm_model, backup=backup, on_usage=on_usage),
            OpenAICompatible(
                client=client, model=s.quarantine_model, backup=backup, on_usage=on_usage
            ),
        )

    return build


def get_connect() -> Connect:
    url = get_settings().mcp_internal_url
    return lambda bearer: mcp_caller(url, bearer)


def resting(message: str) -> ApiError:
    return ApiError(
        503,
        "GENIE_RESTING",
        message,
        hint="Search, menus, the cart and orders still work, in the app and over /mcp.",
    )


class ChatIn(BaseModel):
    message: str = Field(default="", max_length=1000)
    # Set by the confirm button: the preview it was drawn on, never just "yes".
    confirm: str | None = Field(default=None, max_length=1024)
    # With `confirm`: when to send it, as picked on the card. Left out, nothing changes.
    place_at: AwareDatetime | Literal["now"] | None = None
    # Set after the user changed the cart by hand: preview it again, without a model.
    review: bool = False

    @model_validator(mode="after")
    def _not_empty(self) -> ChatIn:
        if not self.message.strip() and self.confirm is None and not self.review:
            raise ValueError("message is empty")
        return self


class ConversationOut(BaseModel):
    messages: list[Message]


def frame(event: Event) -> str:
    return f"event: {event.type}\ndata: {json.dumps(event.data, ensure_ascii=False)}\n\n"


_busy: set[uuid.UUID] = set()
_running: set[asyncio.Task[None]] = set()  # keeps turns alive after a disconnect


async def turn_span() -> AsyncIterator[trace.Span]:
    # A request-scoped dependency exits after streaming, including on disconnect.
    span = trace.get_tracer(__name__).start_span("genie.turn", context=Context())
    try:
        yield span
    finally:
        span.end()


@router.post("/chat")
async def chat(
    body: ChatIn,
    request: Request,
    user: CurrentUser,
    models: Annotated[ModelFactory, Depends(get_models)],
    connect_mcp: Annotated[Connect, Depends(get_connect)],
    span: Annotated[trace.Span, Depends(turn_span, scope="request")],
) -> StreamingResponse:
    await ledger.check_budget(user.id)
    if user.id in _busy:
        raise ApiError(
            409, "TURN_IN_PROGRESS", "Genie is still answering.", hint="Wait for the reply."
        )
    _busy.add(user.id)
    queue: asyncio.Queue[Event | None] = asyncio.Queue()
    bearer = bearer_token(request)
    text = body.message.strip() or ("Check my cart." if body.review else "Yes, place the order.")

    async def turn() -> None:
        meter = ledger.Meter()
        try:
            conversation_id, state = await store.latest(user.id)
            planner, reader = models(meter.add)
            async with connect_mcp(bearer) as call:
                taste, usual = await store.preferences(user)
                deps = Deps(
                    llm=planner,
                    call_tool=call,
                    quarantine=Quarantine(reader),
                    taste=taste,
                    usual=usual,
                )
                try:
                    async for event in run_turn(
                        deps,
                        state,
                        text,
                        confirm=body.confirm,
                        review=body.review,
                        place_at=body.place_at,
                    ):
                        queue.put_nowait(meter.observe(event))
                finally:
                    await store.save(user.id, conversation_id, state)
        except Exception:
            logger.exception("Genie turn failed")
            data = {"code": "INTERNAL", "message": "Something went wrong. Please try again."}
            queue.put_nowait(Event(type="error", data=data))
        finally:
            _busy.discard(user.id)
            queue.put_nowait(None)
            await ledger.record(user.id, meter)

    # create_task copies this context. Never hold a context token across an SSE yield.
    with trace.use_span(span, record_exception=False, set_status_on_exception=False):
        task = asyncio.create_task(turn())
    _running.add(task)
    task.add_done_callback(_running.discard)

    async def stream() -> AsyncIterator[str]:
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), HEARTBEAT_SECONDS)
            except TimeoutError:
                yield ": keep-alive\n\n"
                continue
            if event is None:
                return
            yield frame(event)

    headers = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}
    return StreamingResponse(stream(), media_type="text/event-stream", headers=headers)


@router.get("/conversation")
async def conversation(user: CurrentUser) -> ConversationOut:
    _, state = await store.latest(user.id)
    return ConversationOut(messages=state.messages)


@router.delete("/conversation", status_code=status.HTTP_204_NO_CONTENT)
async def reset(user: CurrentUser) -> None:
    await store.clear(user.id)
