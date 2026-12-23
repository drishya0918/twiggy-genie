"""Record real model answers once, then replay them in every test run for free.

An answer is found by a hash of the exact prompt. Change a prompt or the facts that go into
it and the test fails, naming the command that records it again.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from genie.llm import LLM, ChatMessages

FILE = Path(__file__).parent / "fixtures" / "conversations.json"


def _key(purpose: str, messages: ChatMessages) -> str:
    raw = json.dumps([purpose, messages], ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()[:20]


class Recorder:
    def __init__(self, llm: LLM) -> None:
        self._llm = llm
        self.answers: dict[str, Any] = {}

    async def parse(self, purpose: str, messages: ChatMessages, schema: type[BaseModel]) -> Any:
        answer = await self._llm.parse(purpose, messages, schema)
        self.answers[_key(purpose, messages)] = answer
        return answer

    async def stream(self, purpose: str, messages: ChatMessages) -> AsyncIterator[str]:
        parts = [part async for part in self._llm.stream(purpose, messages)]
        self.answers[_key(purpose, messages)] = "".join(parts)
        for part in parts:
            yield part


class Replayer:
    def __init__(self) -> None:
        self._answers: dict[str, Any] = json.loads(FILE.read_text(encoding="utf-8"))

    def _find(self, purpose: str, messages: ChatMessages) -> Any:
        try:
            return self._answers[_key(purpose, messages)]
        except KeyError:
            raise AssertionError(
                f"No recorded {purpose} answer for this prompt. If the change is intended, run "
                "python scripts/record_conversations.py (costs under a cent) and review the diff."
            ) from None

    async def parse(self, purpose: str, messages: ChatMessages, schema: type[BaseModel]) -> Any:
        return self._find(purpose, messages)

    async def stream(self, purpose: str, messages: ChatMessages) -> AsyncIterator[str]:
        text: str = self._find(purpose, messages)
        for i in range(0, len(text), 9):
            yield text[i : i + 9]
