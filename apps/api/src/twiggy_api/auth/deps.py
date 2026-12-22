"""FastAPI dependencies that resolve the calling user. Every user-owned query takes the
`User` from here — never a user id from the request body."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy_api.auth.api_tokens import looks_like_api_token, resolve_api_token
from twiggy_api.auth.tokens import decode_access_token
from twiggy_api.db.engine import get_session
from twiggy_api.db.models import User
from twiggy_api.errors import unauthorized

# scope="function" commits BEFORE the response is sent. FastAPI's default runs the commit
# after it, so a client could use a new token or order before it exists, or be told that a
# write succeeded when its commit then failed.
SessionDep = Annotated[AsyncSession, Depends(get_session, scope="function")]


def bearer_token(request: Request) -> str:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise unauthorized()
    return token.strip()


async def current_user(request: Request, session: SessionDep) -> User:
    """Accepts a login access token (web app) or a per-user API token (MCP clients)."""
    token = bearer_token(request)
    if looks_like_api_token(token):
        return await resolve_api_token(session, token)
    user_id = decode_access_token(token)
    user = await session.get(User, user_id)
    if user is None:
        raise unauthorized()
    return user


CurrentUser = Annotated[User, Depends(current_user)]


async def optional_user(request: Request, session: SessionDep) -> User | None:
    """Like `current_user` but anonymous requests are allowed. A *bad* token is still 401:
    silently downgrading to anonymous would hide auth bugs from MCP clients."""
    if not request.headers.get("authorization"):
        return None
    return await current_user(request, session)


OptionalUser = Annotated[User | None, Depends(optional_user)]
