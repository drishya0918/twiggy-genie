"""FastAPI dependencies that resolve the calling user. Every user-owned query takes the
`User` from here — never a user id from the request body."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy_api.auth.tokens import decode_access_token
from twiggy_api.db.engine import get_session
from twiggy_api.db.models import User
from twiggy_api.errors import unauthorized

SessionDep = Annotated[AsyncSession, Depends(get_session)]


def bearer_token(request: Request) -> str:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise unauthorized()
    return token.strip()


async def current_user(request: Request, session: SessionDep) -> User:
    user_id = decode_access_token(bearer_token(request))
    user = await session.get(User, user_id)
    if user is None:
        raise unauthorized()
    return user


CurrentUser = Annotated[User, Depends(current_user)]
