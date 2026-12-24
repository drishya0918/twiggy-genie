from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from twiggy_api.confirm import tokens
from twiggy_api.confirm.store import _secret, ensure_unused, issue_confirmation, redeem
from twiggy_api.db.models import Cart, User
from twiggy_api.errors import ApiError

pytestmark = pytest.mark.db
NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)


async def _setup(db: async_sessionmaker[AsyncSession], total: int = 50_000) -> tuple[User, str]:
    async with db.begin() as s:
        user = User(email=f"c{datetime.now().timestamp()}@example.com", password_hash="x")
        s.add(user)
        await s.flush()
        cart = Cart(user_id=user.id)
        s.add(cart)
        await s.flush()
        token, _ = await issue_confirmation(
            s, user_id=user.id, cart_id=cart.id, cart_hash="h" * 64, total_paise=total, now=NOW
        )
    return user, token


async def test_redeem_once_then_used(db: async_sessionmaker[AsyncSession]) -> None:
    user, token = await _setup(db)
    async with db.begin() as s:
        claims = await redeem(s, token, user_id=user.id, current_cart_hash="h" * 64, now=NOW)
        assert claims.total_paise == 50_000
        assert claims.high_value is False
    async with db.begin() as s:
        with pytest.raises(ApiError) as e:
            await redeem(s, token, user_id=user.id, current_cart_hash="h" * 64, now=NOW)
    assert e.value.code == "CONFIRMATION_USED"


async def test_failed_transaction_does_not_burn_the_confirmation(
    db: async_sessionmaker[AsyncSession],
) -> None:
    user, token = await _setup(db)

    async def redeem_then_fail() -> None:
        async with db.begin() as s:
            await redeem(s, token, user_id=user.id, current_cart_hash="h" * 64, now=NOW)
            raise RuntimeError("order insert failed")  # rolls the redemption back

    with pytest.raises(RuntimeError):
        await redeem_then_fail()
    async with db.begin() as s:
        await redeem(s, token, user_id=user.id, current_cart_hash="h" * 64, now=NOW)


async def test_concurrent_redeem_has_exactly_one_winner(
    db: async_sessionmaker[AsyncSession],
) -> None:
    user, token = await _setup(db)

    async def attempt() -> str:
        try:
            async with db.begin() as s:
                await redeem(s, token, user_id=user.id, current_cart_hash="h" * 64, now=NOW)
                await asyncio.sleep(0.05)  # hold the row lock while the other waits
            return "ok"
        except ApiError as exc:
            return exc.code

    results = sorted(await asyncio.gather(*(attempt() for _ in range(5))))
    assert results.count("ok") == 1
    assert set(results) - {"ok"} == {"CONFIRMATION_USED"}


async def test_high_value_flag_and_expiry(db: async_sessionmaker[AsyncSession]) -> None:
    user, token = await _setup(db, total=250_000)  # ₹2,500 > ₹2,000 threshold
    async with db.begin() as s:
        with pytest.raises(ApiError) as e:
            await redeem(
                s,
                token,
                user_id=user.id,
                current_cart_hash="h" * 64,
                now=NOW + timedelta(minutes=6),
            )
    assert e.value.code == "CONFIRMATION_EXPIRED"
    async with db.begin() as s:
        claims = await redeem(s, token, user_id=user.id, current_cart_hash="h" * 64, now=NOW)
    assert claims.high_value is True


async def test_ensure_unused_reports_a_replay_before_anything_else(
    db: async_sessionmaker[AsyncSession],
) -> None:
    user, token = await _setup(db)
    async with db.begin() as s:
        await ensure_unused(s, token, user_id=user.id)
        await redeem(s, token, user_id=user.id, current_cart_hash="h" * 64, now=NOW)
    async with db.begin() as s:
        with pytest.raises(ApiError) as e:
            await ensure_unused(s, token, user_id=user.id)
    assert e.value.code == "CONFIRMATION_USED"


async def test_a_genuine_signature_the_database_never_saw_is_refused(
    db: async_sessionmaker[AsyncSession],
) -> None:
    """Signed by us in a transaction that rolled back: valid on paper, but never issued."""
    user, _ = await _setup(db)
    ghost, _ = tokens.issue(
        _secret(),
        user_id=user.id,
        cart_hash="h" * 64,
        total_paise=100,
        high_value=False,
        now=NOW,
        ttl=timedelta(minutes=5),
    )
    async with db.begin() as s:
        with pytest.raises(ApiError) as e:
            await redeem(s, ghost, user_id=user.id, current_cart_hash="h" * 64, now=NOW)
    assert e.value.code == "CONFIRMATION_INVALID"
