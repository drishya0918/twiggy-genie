from __future__ import annotations

from dataclasses import dataclass

import pytest
from httpx import ASGITransport, AsyncClient
from hypothesis import given
from hypothesis import strategies as st
from starlette.responses import PlainTextResponse
from starlette.types import Receive, Scope, Send

from twiggy_api.config import Settings
from twiggy_api.ops.ratelimit import RateLimitMiddleware, TokenBucket

SECOND = 1_000_000_000


@dataclass
class Clock:
    now: int = 0

    def __call__(self) -> int:
        return self.now


@given(
    rate=st.integers(1, 1200),
    burst=st.integers(1, 20),
    delays=st.lists(st.integers(0, 2 * SECOND), max_size=100),
)
def test_admissions_respect_token_budget(rate: int, burst: int, delays: list[int]) -> None:
    clock = Clock()
    buckets = TokenBucket(rate, burst, clock=clock)
    admitted = 0
    for delay in [0, *delays]:
        clock.now += delay
        admitted += buckets.consume("client") == 0
        assert admitted * 60 * SECOND <= burst * 60 * SECOND + rate * clock.now


def test_key_cap_rejects_new_keys_until_an_idle_key_expires() -> None:
    clock = Clock()
    buckets = TokenBucket(60, 2, clock=clock, max_keys=2, idle_seconds=1)
    assert buckets.consume("a") == 0
    assert buckets.consume("b") == 0
    assert buckets.consume("c") == 2
    assert buckets.consume("a") == 0
    clock.now = SECOND
    assert buckets.consume("a") == 0
    assert buckets.consume("c") == 1
    clock.now = 2 * SECOND
    assert buckets.consume("c") == 0
    assert buckets.consume("b") == 1


async def ok(scope: Scope, receive: Receive, send: Send) -> None:
    await PlainTextResponse("ok")(scope, receive, send)


def client() -> AsyncClient:
    settings = Settings(
        rate_limit_per_minute=60,
        rate_limit_burst=1,
        rate_limit_ip_burst=4,
        rate_limit_auth_burst=1,
        rate_limit_eval_burst=2,
    )
    app = RateLimitMiddleware(ok, settings=settings, clock=Clock())
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_token_buckets_and_error_response() -> None:
    async with client() as http:
        a = {"Authorization": "Bearer fake-a"}
        b = {"Authorization": "Bearer fake-b"}
        assert (await http.get("/api/restaurants", headers=a)).status_code == 200
        refused = await http.post("/mcp", headers=a)
        assert refused.status_code == 429
        assert refused.headers["Retry-After"] == "1"
        assert refused.json()["error"]["code"] == "RATE_LIMITED"
        assert refused.json()["error"]["hint"]
        assert (await http.post("/mcp", headers=b)).status_code == 200


async def test_rotating_tokens_hit_ip_limit_and_exempt_requests_still_pass() -> None:
    async with client() as http:
        for i in range(4):
            assert (await http.get("/api", headers={"Authorization": f"Bearer {i}"})).is_success
        assert (
            await http.get("/api", headers={"Authorization": "Bearer fifth"})
        ).status_code == 429
        assert (await http.get("/healthz")).is_success
        assert (await http.options("/mcp")).is_success
        assert (await http.post("/healthz")).status_code == 429


async def test_anonymous_requests_share_primary_ip_bucket() -> None:
    async with client() as http:
        assert (await http.get("/api")).is_success
        assert (await http.post("/mcp")).status_code == 429


@pytest.mark.parametrize(
    ("allowed_paths", "refused_path"),
    [
        (["/api/auth/login"], "/api/auth/signup"),
        (["/api/eval/token", "/api/eval/token"], "/api/eval/token"),
    ],
)
async def test_stricter_post_limits(allowed_paths: list[str], refused_path: str) -> None:
    async with client() as http:
        for i, path in enumerate(allowed_paths):
            response = await http.post(path, headers={"Authorization": f"Bearer {i}"})
            assert response.is_success
        response = await http.post(refused_path, headers={"Authorization": "Bearer fresh"})
        assert response.status_code == 429
        assert (await http.get(refused_path, headers={"Authorization": "Bearer fresh"})).is_success
