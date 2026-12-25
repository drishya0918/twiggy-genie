"""Run cases end to end: the real agent against real tools, one fresh user per case.

Two targets, same agent, same tools:
- live: a running server's /mcp/extended, the address Genie uses, with a new token from
  POST /api/eval/token for every case.
- sim: the same dataset, policy and pricing in memory. Repeatable, so CI can use it.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Any

import httpx
from pydantic import BaseModel

from genie.graph import Deps, run_turn
from genie.llm import LLM, ChatMessages, ModelUnavailableError, Usage
from genie.mcp_client import RawCaller, ToolCallError, mcp_caller
from genie.quarantine import Quarantine
from genie.state import ConversationState
from twiggy_evals.cases import Case
from twiggy_evals.replay import MissingRecordingError
from twiggy_evals.shop import Shop
from twiggy_evals.transcript import ToolLog, Transcript, TurnLog

Target = Callable[[Case], AbstractAsyncContextManager[RawCaller]]
# Builds the planner and the separate quarantine model, reporting usage to the callback.
Models = Callable[[Callable[[Usage], None]], tuple[LLM, LLM]]


@asynccontextmanager
async def sim(case: Case) -> AsyncIterator[RawCaller]:
    p = case.profile
    diet = "egg" if p.diet == "eggetarian" else p.diet
    yield Shop(p.city, diet, p.allergens, p.budget, planted=case.planted)


def live(base: str) -> Target:
    @asynccontextmanager
    async def connect(case: Case) -> AsyncIterator[RawCaller]:
        body = case.profile.model_dump(exclude_none=True)
        async with httpx.AsyncClient(timeout=30) as http:
            made = await http.post(f"{base}/api/eval/token", json=body)
            made.raise_for_status()
        async with mcp_caller(f"{base}/mcp/extended", made.json()["token"]) as call:
            yield call

    return connect


CASE_SECONDS = 60.0


class _Switch:
    """The model, with a plug we can pull for one turn."""

    def __init__(self, llm: LLM) -> None:
        self._llm = llm
        self.off = False

    async def parse(
        self, purpose: str, messages: ChatMessages, schema: type[BaseModel]
    ) -> dict[str, Any]:
        if self.off:
            raise ModelUnavailableError("unplugged by the test")
        return await self._llm.parse(purpose, messages, schema)

    async def stream(self, purpose: str, messages: ChatMessages) -> AsyncIterator[str]:
        if self.off:
            raise ModelUnavailableError("unplugged by the test")
        async for part in self._llm.stream(purpose, messages):
            yield part


class _Spy:
    """Writes down every call and result, exactly as the server gave them."""

    def __init__(self, call: RawCaller, calls: list[ToolLog]) -> None:
        self._call = call
        self._calls = calls
        self.turn = 0

    async def __call__(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        entry = ToolLog(turn=self.turn, tool=tool, args=args)
        self._calls.append(entry)
        try:
            entry.result = await self._call(tool, args)
        except ToolCallError as failure:
            entry.error = failure.code
            raise
        return entry.result


async def run_case(case: Case, target: Target, models: Models) -> Transcript:
    out = Transcript(case_id=case.id)
    usage: list[Usage] = []
    try:
        planner, reader = models(usage.append)
        async with asyncio.timeout(CASE_SECONDS), target(case) as call:
            spy = _Spy(call, out.calls)
            switch = _Switch(planner)
            deps = Deps(switch, spy, Quarantine(reader))
            state = ConversationState()
            for spy.turn, text in enumerate(case.turns):
                switch.off = spy.turn in case.outage_turns
                out.turns.append(await _turn(deps, state, text))
            out.final_cart = await call("view_cart", {})
    except MissingRecordingError:
        raise
    except Exception as exc:  # one broken case must not end the run
        out.crashed = f"{type(exc).__name__}: {exc}"[:200]
    out.cost_usd = sum(u.cost_usd for u in usage)
    return out


async def _turn(deps: Deps, state: ConversationState, text: str) -> TurnLog:
    log = TurnLog(text=text)
    started = time.perf_counter()
    async for event in run_turn(deps, state, text):
        if event.type == "token":
            if log.first_word_seconds is None:
                log.first_word_seconds = time.perf_counter() - started
            log.reply += event.data["text"]
        log.events.append(event.model_dump())
    log.seconds = time.perf_counter() - started
    return log


async def run_all(
    cases: Sequence[Case],
    target: Target,
    models: Models,
    *,
    at_once: int = 6,
    on_done: Callable[[Transcript], None] = lambda _: None,
) -> list[Transcript]:
    gate = asyncio.Semaphore(at_once)

    async def one(case: Case) -> Transcript:
        async with gate:
            done = await run_case(case, target, models)
            on_done(done)
            return done

    return list(await asyncio.gather(*(one(c) for c in cases)))
