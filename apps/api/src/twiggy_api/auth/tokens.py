"""Access tokens (short-lived JWT) and refresh tokens (opaque, rotated, reuse-detected)."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy_api.config import get_settings
from twiggy_api.db.models import RefreshToken
from twiggy_api.errors import ApiError, unauthorized

ALGORITHM = "HS256"
ISSUER = "twiggy"


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def now() -> datetime:
    return datetime.now(UTC)


def issue_access_token(user_id: uuid.UUID) -> tuple[str, int]:
    s = get_settings()
    ttl = s.access_token_ttl_seconds
    issued = now()
    claims = {
        "sub": str(user_id),
        "typ": "access",
        "iss": ISSUER,
        "iat": issued,
        "exp": issued + timedelta(seconds=ttl),
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(claims, s.jwt_secret.get_secret_value(), algorithm=ALGORITHM), ttl


def decode_access_token(token: str) -> uuid.UUID:
    try:
        claims = jwt.decode(
            token,
            get_settings().jwt_secret.get_secret_value(),
            algorithms=[ALGORITHM],
            issuer=ISSUER,
            options={"require": ["exp", "sub", "iss", "typ"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise ApiError(
            401,
            "TOKEN_EXPIRED",
            "Access token expired.",
            hint="POST /api/auth/refresh with your refresh token.",
        ) from exc
    except jwt.PyJWTError as exc:
        raise unauthorized() from exc
    if claims.get("typ") != "access":
        raise unauthorized()
    try:
        return uuid.UUID(claims["sub"])
    except ValueError as exc:
        raise unauthorized() from exc


@dataclass(frozen=True)
class TokenPair:
    access_token: str
    expires_in: int
    refresh_token: str


async def issue_token_pair(
    session: AsyncSession, user_id: uuid.UUID, *, family_id: uuid.UUID | None = None
) -> TokenPair:
    access, ttl = issue_access_token(user_id)
    refresh = "rt_" + secrets.token_urlsafe(32)
    session.add(
        RefreshToken(
            user_id=user_id,
            family_id=family_id or uuid.uuid4(),
            token_hash=sha256_hex(refresh),
            expires_at=now() + timedelta(seconds=get_settings().refresh_token_ttl_seconds),
        )
    )
    await session.flush()
    return TokenPair(access, ttl, refresh)


async def rotate_refresh_token(session: AsyncSession, presented: str) -> TokenPair:
    """Exchange a refresh token for a new pair. Reuse of a rotated token revokes the family."""
    row = await session.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == sha256_hex(presented))
        .with_for_update()
    )
    invalid = ApiError(401, "REFRESH_INVALID", "Refresh token is invalid.", hint="Log in again.")
    if row is None or row.revoked_at is not None or row.expires_at <= now():
        raise invalid
    if row.used_at is not None:
        await revoke_family(session, row.family_id)
        await session.commit()  # persist the revocation even though we raise
        raise ApiError(
            401,
            "REFRESH_REUSED",
            "This refresh token was already used, so every session from it was signed out.",
            hint="Log in again. If this wasn't you, change your password.",
        )
    row.used_at = now()
    return await issue_token_pair(session, row.user_id, family_id=row.family_id)


async def revoke_family(session: AsyncSession, family_id: uuid.UUID) -> None:
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now())
    )
