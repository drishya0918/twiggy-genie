"""Record real model answers once, then replay them for free.

An answer is found by a hash of the exact prompt, so a changed prompt can't silently reuse
an old answer: it fails, or (when a model is given) pays for just the missing ones.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from genie.llm import LLM, ChatMessages, ModelUnavailableError


def prompt_key(purpose: str, messages: ChatMessages) -> str:
    raw = json.dumps([purpose, messages], ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()[:20]


class MissingRecordingError(AssertionError):
    pass


class Cassette:
    """Recorded answers. Only answers used in this run are saved, so stale ones drop out."""

    def __init__(self, path: Path, how_to_record: str) -> None:
        self.path = path
        self._how = how_to_record
        self._saved: dict[str, Any] = (
            json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        )
        self.used: dict[str, Any] = {}
        self.paid = 0
        self._locks: dict[str, asyncio.Lock] = {}

    async def get(self, key: str, purpose: str, ask: Callable[[], Awaitable[Any]] | None) -> Any:
        async with self._locks.setdefault(key, asyncio.Lock()):
            if key in self.used:
                return self.used[key]
            if key in self._saved:
                answer = self._saved[key]
            elif ask is None:
                raise MissingRecordingError(f"No recorded {purpose} answer. {self._how}")
            else:
                answer = await ask()
                self.paid += 1
            self.used[key] = answer
            return answer

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(self.used, ensure_ascii=False, indent=1, sort_keys=True)
        self.path.write_text(text + "\n", encoding="utf-8", newline="\n")


class CachedLLM:
    """Answers from a cassette. Asks `live` only for prompts that aren't on it."""

    def __init__(self, cassette: Cassette, live: LLM | None = None) -> None:
        self._cassette = cassette
        self._live = live

    async def parse(
        self, purpose: str, messages: ChatMessages, schema: type[BaseModel]
    ) -> dict[str, Any]:
        live = self._live

        async def ask() -> Any:
            assert live is not None
            return await live.parse(purpose, messages, schema)

        key = prompt_key(purpose, messages)
        answer: dict[str, Any] = await self._cassette.get(key, purpose, ask if live else None)
        return answer

    async def stream(self, purpose: str, messages: ChatMessages) -> AsyncIterator[str]:
        live = self._live

        async def ask() -> str:
            assert live is not None
            text = "".join([part async for part in live.stream(purpose, messages)])
            if not text:
                raise ModelUnavailableError("empty answer")
            return text

        key = prompt_key(purpose, messages)
        text: str = await self._cassette.get(key, purpose, ask if live else None)
        for i in range(0, len(text), 9):
            yield text[i : i + 9]
