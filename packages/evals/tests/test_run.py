from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from genie.llm import LLM, ChatMessages, Usage
from genie.mcp_client import RawCaller
from twiggy_evals.cases import Case, load_samples
from twiggy_evals.oracle import Oracle
from twiggy_evals.replay import CachedLLM, Cassette, MissingRecordingError
from twiggy_evals.run import run_all, run_case, sim


class Fake:
    """Understands every message as an order for the same words."""

    def __init__(self) -> None:
        self.asked = 0

    async def parse(
        self, purpose: str, messages: ChatMessages, schema: type[BaseModel]
    ) -> dict[str, Any]:
        self.asked += 1
        return {"kind": "order", "dish_query": "paneer", "max_total_inr": 400}

    async def stream(self, purpose: str, messages: ChatMessages) -> AsyncIterator[str]:
        self.asked += 1
        yield "Here you go. Shall I place it?"


def models(llm: LLM) -> Callable[[Callable[[Usage], None]], tuple[LLM, LLM]]:
    return lambda _: (llm, llm)


def sample(number: int) -> Case:
    return load_samples()[number - 1]


async def test_a_case_runs_end_to_end_and_records_what_the_server_said() -> None:
    run = await run_case(sample(1), sim, models(Fake()))
    assert not run.crashed
    assert run.calls[0].tool == "search_restaurants"
    assert run.final_cart is not None
    assert run.turns[0].first_word_seconds is not None


async def test_one_crash_does_not_stop_the_others() -> None:
    @asynccontextmanager
    async def flaky(case: Case) -> AsyncIterator[RawCaller]:
        if case.id == "S01":
            raise ConnectionError("no route")
        async with sim(case) as call:
            yield call

    broken = sample(1)
    first, second = await run_all([broken, sample(7)], flaky, models(Fake()))
    assert first.crashed
    assert not second.crashed
    assert Oracle().judge(broken, first).misses[0].startswith("crashed")


async def test_recordings_are_paid_for_once_and_replays_never_pay(tmp_path: Path) -> None:
    path, model = tmp_path / "tape.json", Fake()
    tape = Cassette(path, "Record it.")
    await run_case(sample(1), sim, models(CachedLLM(tape, model)))
    tape.save()
    paid = model.asked
    again = Cassette(path, "Record it.")
    await run_case(sample(1), sim, models(CachedLLM(again, model)))
    assert (model.asked, again.paid) == (paid, 0)
    await run_case(sample(1), sim, models(CachedLLM(Cassette(path, "Record it."))))
    with pytest.raises(MissingRecordingError, match="Record it"):
        await run_case(sample(2), sim, models(CachedLLM(Cassette(tmp_path / "none", "Record it."))))
