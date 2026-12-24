"""Per-call plumbing for MCP tools: who is calling, a DB session, and error translation.

Identity comes only from the verified bearer token (`get_access_token().subject`), never
from tool arguments, so a prompt-injected model can't act as another user by passing an id.
"""

from __future__ import annotations

import functools
import inspect
import json
import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from time import monotonic_ns

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.mcpserver.exceptions import ToolError
from opentelemetry import trace
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from twiggy_api.db.engine import session_factory
from twiggy_api.db.models import User
from twiggy_api.errors import ApiError
from twiggy_api.ops.audit import AuditOutcome, write_audit_event

_logger = logging.getLogger(__name__)
_factory: async_sessionmaker[AsyncSession] | None = None


def use_session_factory(factory: async_sessionmaker[AsyncSession] | None) -> None:
    """Tests point MCP tools at the test database with this."""
    global _factory
    _factory = factory


@asynccontextmanager
async def tool_session() -> AsyncIterator[AsyncSession]:
    """One transaction per tool call: commit on success, roll back on any error."""
    factory = _factory or session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except BaseException:
            await session.rollback()
            raise


def caller_id() -> uuid.UUID:
    token = get_access_token()
    if token is None or token.subject is None:
        raise ApiError(401, "UNAUTHORIZED", "No authenticated user.")
    return uuid.UUID(token.subject)


async def caller(session: AsyncSession) -> User:
    user = await session.get(User, caller_id())
    if user is None:
        raise ApiError(401, "UNAUTHORIZED", "Unknown user.")
    return user


def _error_json(err: ApiError) -> str:
    return json.dumps({"status": err.status, **err.body()}, ensure_ascii=False)


def tool_errors[**P, R](fn: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
    """Turn `ApiError` into an MCP tool error whose text is the structured, actionable
    error body and audit the call after its transaction exits."""

    signature = inspect.signature(fn)

    @functools.wraps(fn)
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        started = monotonic_ns()
        outcome: AuditOutcome = "error"
        code: str | None = None
        span = trace.get_tracer(__name__).start_span("mcp.tool")
        try:
            result = await fn(*args, **kwargs)
            outcome = "ok"
            return result
        except ApiError as err:
            outcome = "refused" if 400 <= err.status < 500 else "error"
            code = err.code
            raise ToolError(_error_json(err)) from err
        finally:
            span.set_attributes(
                {"tool": fn.__name__, "ok": outcome == "ok", "code": code or outcome.upper()}
            )
            span.end()
            duration_ms = (monotonic_ns() - started) // 1_000_000
            try:
                token = get_access_token()
                bound = signature.bind_partial(*args, **kwargs)
                bound.apply_defaults()
                await write_audit_event(
                    _factory or session_factory(),
                    subject=token.subject if token is not None else None,
                    action=fn.__name__,
                    outcome=outcome,
                    code=code,
                    duration_ms=duration_ms,
                    arguments=bound.arguments,
                )
            except Exception as exc:
                # DB exception messages can contain SQL parameters.
                _logger.warning(
                    "MCP audit write failed for %s (%s)", fn.__name__, type(exc).__name__
                )

    return wrapper
