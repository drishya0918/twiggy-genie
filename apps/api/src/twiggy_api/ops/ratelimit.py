"""In-process rate limits for Twiggy's single-node deployment."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic_ns

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from twiggy_api.auth.tokens import sha256_hex
from twiggy_api.config import Settings
from twiggy_api.errors import ApiError

_SECOND = 1_000_000_000
_MINUTE = 60 * _SECOND


def _ceil_div(numerator: int, denominator: int) -> int:
    return (numerator + denominator - 1) // denominator


@dataclass(slots=True)
class _Bucket:
    credit: int
    seen_at: int


class TokenBucket:
    """Keyed token buckets with an injected monotonic nanosecond clock.

    Idle buckets expire only after they can refill completely. At capacity, new keys
    wait for an idle bucket to expire so key churn cannot reset an active key's quota.
    """

    def __init__(
        self,
        per_minute: int,
        burst: int,
        *,
        clock: Callable[[], int],
        max_keys: int = 10_000,
        idle_seconds: int = 60,
    ) -> None:
        if min(per_minute, burst, max_keys, idle_seconds) < 1:
            raise ValueError("Rate, burst, key cap and idle time must be positive.")
        self._rate = per_minute
        self._capacity = burst * _MINUTE
        self._clock = clock
        self._max_keys = max_keys
        self._idle_ns = max(idle_seconds * _SECOND, _ceil_div(self._capacity, self._rate))
        self._buckets: OrderedDict[str, _Bucket] = OrderedDict()

    def consume(self, key: str) -> int:
        """Consume one token, returning zero on admission or whole seconds to retry."""
        now = self._clock()
        while self._buckets:
            oldest = self._buckets[next(iter(self._buckets))]
            if now - oldest.seen_at < self._idle_ns:
                break
            self._buckets.popitem(last=False)

        bucket = self._buckets.get(key)
        if bucket is None:
            if len(self._buckets) == self._max_keys:
                oldest = self._buckets[next(iter(self._buckets))]
                return _ceil_div(oldest.seen_at + self._idle_ns - now, _SECOND)
            bucket = self._buckets[key] = _Bucket(self._capacity, now)

        # Each token costs one minute of credit units. Each nanosecond earns rate units.
        bucket.credit = min(self._capacity, bucket.credit + (now - bucket.seen_at) * self._rate)
        bucket.seen_at = now
        self._buckets.move_to_end(key)
        if bucket.credit < _MINUTE:
            return _ceil_div(_MINUTE - bucket.credit, self._rate * _SECOND)
        bucket.credit -= _MINUTE
        return 0


class RateLimitMiddleware:
    """Apply per-worker quotas to HTTP requests without buffering ASGI streams."""

    def __init__(
        self, app: ASGIApp, *, settings: Settings, clock: Callable[[], int] = monotonic_ns
    ) -> None:
        self._app = app
        self._primary = TokenBucket(
            settings.rate_limit_per_minute, settings.rate_limit_burst, clock=clock
        )
        self._ip = TokenBucket(
            settings.rate_limit_ip_per_minute, settings.rate_limit_ip_burst, clock=clock
        )
        self._auth = TokenBucket(
            settings.rate_limit_auth_per_minute, settings.rate_limit_auth_burst, clock=clock
        )
        self._eval = TokenBucket(
            settings.rate_limit_eval_per_minute, settings.rate_limit_eval_burst, clock=clock
        )

    def _retry_after(self, scope: Scope) -> int:
        method, path = scope["method"], scope["path"]
        if method == "OPTIONS" or (method == "GET" and path == "/healthz"):
            return 0

        client = scope.get("client")
        ip = client[0] if client else ""
        # Charge the IP first, including requests with invalid or rotating credentials.
        if retry := self._ip.consume(ip):
            return retry
        if (
            method == "POST"
            and path in {"/api/auth/login", "/api/auth/signup"}
            and (retry := self._auth.consume(ip))
        ):
            return retry
        if method == "POST" and path == "/api/eval/token" and (retry := self._eval.consume(ip)):
            return retry

        scheme, _, token = Headers(scope=scope).get("authorization", "").partition(" ")
        token = token.strip()
        key = f"ip:{ip}"
        if scheme.lower() == "bearer" and token:
            key = f"token:{sha256_hex(token)}"
        return self._primary.consume(key)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and (retry := self._retry_after(scope)):
            error = ApiError(
                429,
                "RATE_LIMITED",
                "Too many requests.",
                hint="Wait for the time specified in Retry-After, then retry.",
                headers={"Retry-After": str(retry)},
            )
            response = JSONResponse(error.body(), status_code=error.status, headers=error.headers)
            await response(scope, receive, send)
            return
        await self._app(scope, receive, send)
