"""HMAC-signed confirmation tokens (the `confirmation_id` that preview_order returns).

    cf_<base64url(claims JSON)>.<base64url(HMAC-SHA256(secret, claims))>

The signature makes the id tamper-evident; the claims bind it to user, cart hash, total
and expiry; the nonce is redeemed exactly once (see `confirm.store`). Verification order
matters: signature first (so nothing in a forged token is trusted), then expiry, owner,
and finally whether the cart still matches.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from twiggy_api.errors import ApiError

PREFIX = "cf_"
VERSION = 1


@dataclass(frozen=True)
class Claims:
    nonce: str
    user_id: uuid.UUID
    cart_hash: str
    total_paise: int
    issued_at: datetime
    expires_at: datetime
    high_value: bool

    def to_json(self) -> dict[str, object]:
        return {
            "v": VERSION,
            "n": self.nonce,
            "u": str(self.user_id),
            "h": self.cart_hash,
            "t": self.total_paise,
            "iat": int(self.issued_at.timestamp()),
            "exp": int(self.expires_at.timestamp()),
            "hv": self.high_value,
        }


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(secret: bytes, body: bytes) -> bytes:
    return hmac.new(secret, b"twiggy-confirm-v1:" + body, hashlib.sha256).digest()


def issue(
    secret: bytes,
    *,
    user_id: uuid.UUID,
    cart_hash: str,
    total_paise: int,
    high_value: bool,
    now: datetime,
    ttl: timedelta,
) -> tuple[str, Claims]:
    now = now.replace(microsecond=0)
    claims = Claims(
        nonce=secrets.token_hex(16),
        user_id=user_id,
        cart_hash=cart_hash,
        total_paise=total_paise,
        issued_at=now,
        expires_at=now + ttl,
        high_value=high_value,
    )
    body = json.dumps(claims.to_json(), sort_keys=True, separators=(",", ":")).encode()
    return f"{PREFIX}{_b64(body)}.{_b64(_sign(secret, body))}", claims


def _invalid() -> ApiError:
    return ApiError(
        400,
        "CONFIRMATION_INVALID",
        "That confirmation id is not valid.",
        hint="Call preview_order to get a fresh confirmation id, show it to the user, "
        "and only place the order after they say yes.",
    )


def verify_signature(secret: bytes, token: str) -> Claims:
    """Check format and signature and decode claims. Raises CONFIRMATION_INVALID."""
    if not token.startswith(PREFIX) or token.count(".") != 1:
        raise _invalid()
    body_b64, sig_b64 = token[len(PREFIX) :].split(".")
    try:
        body, sig = _unb64(body_b64), _unb64(sig_b64)
    except (binascii.Error, ValueError) as exc:
        raise _invalid() from exc
    if not hmac.compare_digest(sig, _sign(secret, body)):
        raise _invalid()
    try:
        raw = json.loads(body)
        if raw.get("v") != VERSION:
            raise _invalid()
        return Claims(
            nonce=str(raw["n"]),
            user_id=uuid.UUID(raw["u"]),
            cart_hash=str(raw["h"]),
            total_paise=int(raw["t"]),
            issued_at=datetime.fromtimestamp(int(raw["iat"]), UTC),
            expires_at=datetime.fromtimestamp(int(raw["exp"]), UTC),
            high_value=bool(raw["hv"]),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise _invalid() from exc


def verify(
    secret: bytes,
    token: str,
    *,
    user_id: uuid.UUID,
    current_cart_hash: str,
    now: datetime,
) -> Claims:
    """Full check for place_order. Each failure has its own code and a recovery hint."""
    claims = verify_signature(secret, token)
    if now >= claims.expires_at:
        raise ApiError(
            409,
            "CONFIRMATION_EXPIRED",
            "This confirmation expired (they last 5 minutes).",
            hint="Call preview_order again and re-confirm the order with the user.",
        )
    if claims.user_id != user_id:
        # Same shape as a forgery: don't reveal that the id belongs to someone else.
        raise _invalid()
    if not hmac.compare_digest(claims.cart_hash, current_cart_hash):
        raise ApiError(
            409,
            "CART_CHANGED",
            "The cart or delivery address changed after this confirmation was issued.",
            hint="Call preview_order again so the user can confirm the current cart.",
        )
    return claims
