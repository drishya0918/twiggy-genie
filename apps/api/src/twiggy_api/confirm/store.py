"""Issue and redeem confirmations. The only path from a cart to an order goes through
`redeem`, which (1) verifies the HMAC token, (2) locks the confirmation row, (3) refuses
reuse, expiry, another user's id or a changed cart, and (4) marks it used — all inside the
caller's transaction, so a failed order placement rolls the redemption back too."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy_api.config import get_settings
from twiggy_api.confirm import tokens
from twiggy_api.db.models import Confirmation
from twiggy_api.errors import ApiError


def _secret() -> bytes:
    return get_settings().confirm_hmac_secret.get_secret_value().encode()


async def issue_confirmation(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    cart_id: uuid.UUID,
    cart_hash: str,
    total_paise: int,
    now: datetime,
) -> tuple[str, tokens.Claims]:
    s = get_settings()
    high_value = total_paise > s.high_value_threshold_inr * 100
    token, claims = tokens.issue(
        _secret(),
        user_id=user_id,
        cart_hash=cart_hash,
        total_paise=total_paise,
        high_value=high_value,
        now=now,
        ttl=timedelta(seconds=s.confirmation_ttl_seconds),
    )
    session.add(
        Confirmation(
            nonce=claims.nonce,
            user_id=user_id,
            cart_id=cart_id,
            cart_hash=cart_hash,
            total_paise=total_paise,
            high_value=high_value,
            expires_at=claims.expires_at,
        )
    )
    await session.flush()
    return token, claims


def _used() -> ApiError:
    return ApiError(
        409,
        "CONFIRMATION_USED",
        "This confirmation was already used to place an order.",
        hint="Each confirmation works once. Use track_order for the existing order, or "
        "preview_order again for a new one.",
    )


async def ensure_unused(session: AsyncSession, token: str, *, user_id: uuid.UUID) -> None:
    """Lock the confirmation and refuse a used one. Called before the cart is read, so a
    replay (even a concurrent one) reports CONFIRMATION_USED, not "the cart changed"."""
    claims = tokens.verify_signature(_secret(), token)
    row = await session.scalar(
        select(Confirmation)
        .where(Confirmation.nonce == claims.nonce, Confirmation.user_id == user_id)
        .with_for_update()
    )
    if row is not None and row.used_at is not None:
        raise _used()


async def redeem(
    session: AsyncSession,
    token: str,
    *,
    user_id: uuid.UUID,
    current_cart_hash: str,
    now: datetime,
) -> tokens.Claims:
    claims = tokens.verify(
        _secret(), token, user_id=user_id, current_cart_hash=current_cart_hash, now=now
    )
    row = await session.scalar(
        select(Confirmation).where(Confirmation.nonce == claims.nonce).with_for_update()
    )
    if row is None or row.user_id != user_id or row.cart_hash != claims.cart_hash:
        # Signed by us but unknown to the DB (e.g. issued in a rolled-back transaction).
        raise ApiError(
            400,
            "CONFIRMATION_INVALID",
            "That confirmation id is not valid.",
            hint="Call preview_order to get a fresh confirmation id.",
        )
    if row.used_at is not None:
        raise _used()
    row.used_at = now
    return claims
