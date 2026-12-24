"""Opt-in OTLP tracing. Keep the SDK and exporter off the default startup path."""

from __future__ import annotations

import os
from functools import lru_cache
from typing import TYPE_CHECKING

from opentelemetry import trace
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

if TYPE_CHECKING:
    from opentelemetry.sdk.trace import TracerProvider


def configure() -> TracerProvider | None:
    return _provider() if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT") else None


@lru_cache
def _provider() -> TracerProvider:
    # The global provider can only be installed once, even across app lifespans.
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(resource=Resource.create({"service.name": "twiggy-api"}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
    return provider


class MCPTraceContext:
    """Genie opens one MCP connection per turn. Accept only the W3C parent header."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        parent = Headers(scope=scope).get("traceparent") if scope["type"] == "http" else None
        if not parent:
            await self.app(scope, receive, send)
            return
        context = TraceContextTextMapPropagator().extract({"traceparent": parent})
        with trace.use_span(trace.get_current_span(context), record_exception=False):
            await self.app(scope, receive, send)
