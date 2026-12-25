"""Model access behind a small interface, so tests replay recordings and never pay.

Any OpenAI-compatible endpoint works. Each call reports tokens, cost and latency.
"""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator, Callable
from typing import Any, Protocol

from openai import AsyncOpenAI, BadRequestError, OpenAIError
from opentelemetry import trace
from pydantic import BaseModel

ChatMessages = list[dict[str, str]]


class Usage(BaseModel):
    purpose: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: int = 0


class ModelUnavailableError(Exception):
    """The model failed, timed out or returned something unusable."""


class LLM(Protocol):
    async def parse(
        self, purpose: str, messages: ChatMessages, schema: type[BaseModel]
    ) -> dict[str, Any]: ...

    def stream(self, purpose: str, messages: ChatMessages) -> AsyncIterator[str]: ...


def connect(base_url: str, api_key: str, *, timeout: float = 12.0) -> AsyncOpenAI:
    """One shared client per process, so connections are reused between turns."""
    return AsyncOpenAI(base_url=base_url, api_key=api_key, timeout=timeout, max_retries=1)


class OpenAICompatible:
    def __init__(
        self,
        *,
        client: AsyncOpenAI,
        model: str,
        backup: str = "",
        on_usage: Callable[[Usage], None] = lambda _: None,
    ) -> None:
        self._client = client
        self._model = model
        self._on_usage = on_usage
        self._extra: dict[str, Any] = {"reasoning": {"effort": "low"}}
        if "openrouter.ai" in str(client.base_url):
            # Groq checks our form against its own schema rules and refused more than half of
            # the answers. The other hosts refused none of 173.
            self._extra["provider"] = {"ignore": ["groq"]}
            if backup:
                # OpenRouter moves on to this model by itself when the first one is down.
                self._extra["models"] = [model, backup]

    def _span(self, purpose: str) -> trace.Span:
        # A detached span can safely outlive a stream yield. Never record SDK exceptions.
        return trace.get_tracer(__name__).start_span(
            "genie.llm",
            attributes={
                "purpose": purpose,
                "model": self._model,
                "input_tokens": 0,
                "output_tokens": 0,
                "cost_usd": 0.0,
            },
        )

    def _report(self, purpose: str, usage: Any, started: float, span: trace.Span) -> None:
        extra = (getattr(usage, "model_extra", None) or {}) if usage else {}
        report = Usage(
            purpose=purpose,
            model=self._model,
            input_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            output_tokens=getattr(usage, "completion_tokens", 0) or 0,
            cost_usd=float(extra.get("cost") or 0.0),  # OpenRouter reports real cost
            latency_ms=round((time.perf_counter() - started) * 1000),
        )
        span.set_attribute("input_tokens", report.input_tokens)
        span.set_attribute("output_tokens", report.output_tokens)
        span.set_attribute("cost_usd", report.cost_usd)
        self._on_usage(report)

    async def parse(
        self, purpose: str, messages: ChatMessages, schema: type[BaseModel]
    ) -> dict[str, Any]:
        started = time.perf_counter()
        span = self._span(purpose)
        try:
            request: dict[str, Any] = {
                "model": self._model,
                "messages": messages,
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": schema.__name__,
                        "strict": True,
                        "schema": strict_schema(schema),
                    },
                },
                "max_tokens": 900,
                "extra_body": self._extra,
            }
            # About one answer in a hundred is cut off or malformed. Asking again fixes it.
            # (Connection errors are already retried by the SDK.)
            for _ in range(2):
                try:
                    done = await self._client.chat.completions.create(**request)
                except BadRequestError:  # a host refused the model's answer, not our question
                    continue
                self._report(purpose, done.usage, started, span)
                if (parsed := _json_object(done)) is not None:
                    return parsed
        except OpenAIError as exc:
            raise ModelUnavailableError(type(exc).__name__) from exc
        finally:
            span.end()
        raise ModelUnavailableError("unusable answer")

    async def stream(self, purpose: str, messages: ChatMessages) -> AsyncIterator[str]:
        started = time.perf_counter()
        span = self._span(purpose)
        try:
            request: dict[str, Any] = {
                "model": self._model,
                "messages": messages,
                "stream": True,
                "stream_options": {"include_usage": True},
                "max_tokens": 500,
                "extra_body": self._extra,
            }
            chunks = await self._client.chat.completions.create(**request)
            async for chunk in chunks:
                if chunk.usage:
                    self._report(purpose, chunk.usage, started, span)
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
        except OpenAIError as exc:
            raise ModelUnavailableError(type(exc).__name__) from exc
        finally:
            span.end()


def _json_object(done: Any) -> dict[str, Any] | None:
    try:
        parsed = json.loads(done.choices[0].message.content or "")
    except (json.JSONDecodeError, IndexError, TypeError):
        return None
    return parsed if isinstance(parsed, dict) else None


def strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Pydantic's schema in the subset strict structured output accepts everywhere: every
    property required, nothing extra, and no range keywords (code validates ranges)."""
    drop = {"title", "default", "minimum", "maximum", "exclusiveMinimum", "maxLength", "maxItems"}

    def clean(node: Any) -> Any:
        if isinstance(node, list):
            return [clean(n) for n in node]
        if not isinstance(node, dict):
            return node
        out: dict[str, Any] = {}
        for key, value in node.items():
            if key in ("properties", "$defs"):
                out[key] = {name: clean(sub) for name, sub in value.items()}
            elif key not in drop:
                out[key] = clean(value)
        if "properties" in out:
            out["required"] = list(out["properties"])
            out["additionalProperties"] = False
        return out

    schema: dict[str, Any] = clean(model.model_json_schema())
    return schema
