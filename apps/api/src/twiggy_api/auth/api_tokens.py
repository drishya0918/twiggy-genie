"""Per-user API tokens for MCP clients (Claude Desktop, Cursor, Inspector, graders).

Format: `tg_<8-char prefix>_<43-char secret>`. Only SHA-256(token) is stored — the token
has 256 bits of entropy, so a fast hash is the right tool (no need for Argon2 here). The
plaintext is shown exactly once, at creation.
"""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy_api.auth.tokens import now, sha256_hex
from twiggy_api.db.models import ApiToken, User
from twiggy_api.errors import ApiError, unauthorized

PREFIX = "tg_"
DEFAULT_SCOPES = ("mcp",)
MAX_ACTIVE_TOKENS = 20
_TOUCH_INTERVAL = timedelta(minutes=5)


def looks_like_api_token(token: str) -> bool:
    return token.startswith(PREFIX) and token.count("_") >= 2


async def create_api_token(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    name: str,
    scopes: tuple[str, ...] = DEFAULT_SCOPES,
    expires_at: datetime | None = None,
) -> tuple[ApiToken, str]:
    active = await session.scalars(
        select(ApiToken.id).where(ApiToken.user_id == user_id, ApiToken.revoked_at.is_(None))
    )
    if len(active.all()) >= MAX_ACTIVE_TOKENS:
        raise ApiError(
            409,
            "TOO_MANY_TOKENS",
            f"You already have {MAX_ACTIVE_TOKENS} active API tokens.",
            hint="Revoke one with DELETE /api/tokens/{id}.",
        )
    prefix = secrets.token_hex(4)
    plaintext = f"{PREFIX}{prefix}_{secrets.token_urlsafe(32)}"
    row = ApiToken(
        user_id=user_id,
        name=name,
        prefix=f"{PREFIX}{prefix}",
        token_hash=sha256_hex(plaintext),
        scopes=list(scopes),
        expires_at=expires_at,
    )
    session.add(row)
    await session.flush()
    return row, plaintext


async def resolve_api_token(session: AsyncSession, token: str, *, scope: str = "mcp") -> User:
    """Return the token's owner or raise 401. Revoked, expired or out-of-scope tokens fail
    identically so a caller can't probe which tokens exist."""
    row = await session.scalar(select(ApiToken).where(ApiToken.token_hash == sha256_hex(token)))
    t = now()
    if (
        row is None
        or row.revoked_at is not None
        or (row.expires_at is not None and row.expires_at <= t)
        or scope not in row.scopes
    ):
        raise unauthorized("API token is invalid, expired or revoked.")
    if row.last_used_at is None or t - row.last_used_at > _TOUCH_INTERVAL:
        row.last_used_at = t
    user = await session.get(User, row.user_id)
    if user is None:
        raise unauthorized()
    return user


async def revoke_api_token(session: AsyncSession, user_id: uuid.UUID, token_id: uuid.UUID) -> None:
    # Filter on user_id too: revoking someone else's token id looks exactly like "not found".
    row = await session.scalar(
        select(ApiToken).where(ApiToken.id == token_id, ApiToken.user_id == user_id)
    )
    if row is None:
        raise ApiError(
            404, "TOKEN_NOT_FOUND", "No such token.", hint="GET /api/tokens lists yours."
        )
    if row.revoked_at is None:
        row.revoked_at = now()
