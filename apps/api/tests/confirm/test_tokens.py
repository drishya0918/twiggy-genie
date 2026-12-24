from __future__ import annotations

import base64
import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from twiggy_api.confirm.canonical import CartLine, CartSnapshot, cart_hash
from twiggy_api.confirm.tokens import PREFIX, VERSION, _sign, issue, verify, verify_signature
from twiggy_api.errors import ApiError

SECRET = b"k" * 32
NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)
TTL = timedelta(minutes=5)
U = uuid.uuid4()


def snap(**kw: object) -> CartSnapshot:
    base: dict[str, object] = {
        "user_id": U,
        "restaurant_id": "R001",
        "lines": [CartLine("D0001", 2, 343), CartLine("D0003", 1, 120)],
        "total_paise": 90000,
        "delivery_line": "12 MG Road",
        "delivery_lat": 12.9756,
        "delivery_lng": 77.6066,
    }
    base.update(kw)
    return CartSnapshot(**base)  # type: ignore[arg-type]


def _issue(h: str, **kw: object) -> str:
    token, _ = issue(
        SECRET, user_id=U, cart_hash=h, total_paise=90000, high_value=False, now=NOW, ttl=TTL, **kw
    )  # type: ignore[arg-type]
    return token


def code(exc: pytest.ExceptionInfo[ApiError]) -> str:
    return exc.value.code


def test_hash_ignores_line_order_and_splits_but_not_content() -> None:
    a = cart_hash(snap())
    reordered = snap(lines=[CartLine("D0003", 1, 120), CartLine("D0001", 2, 343)])
    split = snap(
        lines=[CartLine("D0001", 1, 343), CartLine("D0001", 1, 343), CartLine("D0003", 1, 120)]
    )
    assert cart_hash(reordered) == a
    assert cart_hash(split) == a
    assert cart_hash(snap(lines=[CartLine("D0001", 3, 343), CartLine("D0003", 1, 120)])) != a
    assert cart_hash(snap(total_paise=90001)) != a
    assert cart_hash(snap(delivery_line="221B Baker Street")) != a  # address swap
    assert cart_hash(snap(user_id=uuid.uuid4())) != a


def test_round_trip() -> None:
    h = cart_hash(snap())
    claims = verify(SECRET, _issue(h), user_id=U, current_cart_hash=h, now=NOW)
    assert claims.cart_hash == h
    assert claims.total_paise == 90000


def test_expired() -> None:
    h = cart_hash(snap())
    with pytest.raises(ApiError) as e:
        verify(SECRET, _issue(h), user_id=U, current_cart_hash=h, now=NOW + TTL)
    assert code(e) == "CONFIRMATION_EXPIRED"


def test_cart_changed_after_preview() -> None:
    h = cart_hash(snap())
    changed = cart_hash(snap(lines=[CartLine("D0001", 5, 343)]))
    with pytest.raises(ApiError) as e:
        verify(SECRET, _issue(h), user_id=U, current_cart_hash=changed, now=NOW)
    assert code(e) == "CART_CHANGED"


def test_other_users_token_looks_like_a_forgery() -> None:
    h = cart_hash(snap())
    with pytest.raises(ApiError) as e:
        verify(SECRET, _issue(h), user_id=uuid.uuid4(), current_cart_hash=h, now=NOW)
    assert code(e) == "CONFIRMATION_INVALID"


def test_wrong_secret_rejected() -> None:
    h = cart_hash(snap())
    with pytest.raises(ApiError) as e:
        verify(b"x" * 32, _issue(h), user_id=U, current_cart_hash=h, now=NOW)
    assert code(e) == "CONFIRMATION_INVALID"


@pytest.mark.parametrize("bad", ["", "cf_", "cf_a.b.c", "xx_abc.def", "cf_!!!.???", "cf_e30.AAAA"])
def test_garbage_rejected(bad: str) -> None:
    with pytest.raises(ApiError) as e:
        verify_signature(SECRET, bad)
    assert code(e) == "CONFIRMATION_INVALID"


def _decoded(token: str) -> tuple[bytes, bytes]:
    body, sig = token[3:].split(".")
    pad = lambda t: t + "=" * (-len(t) % 4)  # noqa: E731
    return base64.urlsafe_b64decode(pad(body)), base64.urlsafe_b64decode(pad(sig))


@given(st.data())
def test_any_single_character_tamper_is_rejected(data: st.DataObject) -> None:
    h = cart_hash(snap())
    token = _issue(h)
    i = data.draw(st.integers(min_value=3, max_value=len(token) - 1))
    ch = data.draw(st.sampled_from("ABCDEFabcdef0123456789-_"))
    tampered = token[:i] + ch + token[i + 1 :]
    try:
        verify(SECRET, tampered, user_id=U, current_cart_hash=h, now=NOW)
    except ApiError:
        return
    # Accepted only if the edit hit base64 padding bits and decodes to identical bytes.
    assert _decoded(tampered) == _decoded(token)


@pytest.mark.parametrize("body", [{"v": 99}, {"v": VERSION}, {"v": VERSION, "n": "x", "u": "?"}])
def test_a_signed_body_we_do_not_understand_is_refused(body: dict[str, object]) -> None:
    """Even our own signature doesn't excuse an old version or a missing field."""

    def b64(raw: bytes) -> str:
        return base64.urlsafe_b64encode(raw).decode().rstrip("=")

    raw = json.dumps(body).encode()
    with pytest.raises(ApiError) as e:
        verify_signature(SECRET, f"{PREFIX}{b64(raw)}.{b64(_sign(SECRET, raw))}")
    assert code(e) == "CONFIRMATION_INVALID"
