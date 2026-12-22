"""Per-call plumbing for MCP tools: who is calling, a DB session, and error translation.

Identity comes only from the verified bearer token (`get_access_token().subject`), never
from tool arguments, so a prompt-injected model can't act as another user by passing an id.
"""

from __future__ import annotations

import functools
import json
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from twiggy_api.db.engine import session_factory
from twiggy_api.db.models import User
from twiggy_api.errors import ApiError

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
        raise ToolError(_error_json(ApiError(401, "UNAUTHORIZED", "No authenticated user.")))
    return uuid.UUID(token.subject)


async def caller(session: AsyncSession) -> User:
    user = await session.get(User, caller_id())
    if user is None:
        raise ToolError(_error_json(ApiError(401, "UNAUTHORIZED", "Unknown user.")))
    return user


def _error_json(err: ApiError) -> str:
    return json.dumps({"status": err.status, **err.body()}, ensure_ascii=False)


def tool_errors[**P, R](fn: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
    """Turn `ApiError` into an MCP tool error whose text is the structured, actionable
    error body ({"error": {"code", "message", "hint", "details"}})."""

    @functools.wraps(fn)
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return await fn(*args, **kwargs)
        except ApiError as err:
            raise ToolError(_error_json(err)) from err

    return wrapper
