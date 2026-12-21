from __future__ import annotations

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.db

PW = "tandoori-sunset-42"


async def _signup(client: AsyncClient, email: str = "asha@example.com") -> dict[str, str]:
    r = await client.post("/api/auth/signup", json={"email": email, "password": PW})
    assert r.status_code == 201, r.text
    return r.json()


async def test_signup_login_me(client: AsyncClient) -> None:
    tokens = await _signup(client)
    auth = {"Authorization": f"Bearer {tokens['access_token']}"}
    me = await client.get("/api/auth/me", headers=auth)
    assert me.status_code == 200
    assert me.json()["email"] == "asha@example.com"

    r = await client.post("/api/auth/login", json={"email": "ASHA@example.com", "password": PW})
    assert r.status_code == 200


async def test_duplicate_email_and_weak_password(client: AsyncClient) -> None:
    await _signup(client)
    dup = await client.post("/api/auth/signup", json={"email": "asha@example.com", "password": PW})
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "EMAIL_TAKEN"
    weak = await client.post("/api/auth/signup", json={"email": "b@example.com", "password": "abc"})
    assert weak.status_code == 422


async def test_bad_credentials_same_error_for_unknown_email(client: AsyncClient) -> None:
    await _signup(client)
    wrong = {"email": "asha@example.com", "password": "nope-nope-1"}
    a = await client.post("/api/auth/login", json=wrong)
    b = await client.post("/api/auth/login", json={"email": "ghost@example.com", "password": PW})
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


async def test_refresh_rotates_and_reuse_revokes_family(client: AsyncClient) -> None:
    first = await _signup(client)
    r1 = await client.post("/api/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert r1.status_code == 200
    second = r1.json()
    assert second["refresh_token"] != first["refresh_token"]

    # Replaying the rotated token is theft: the whole family dies, including `second`.
    replay = await client.post("/api/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "REFRESH_REUSED"
    dead = await client.post("/api/auth/refresh", json={"refresh_token": second["refresh_token"]})
    assert dead.status_code == 401


async def test_missing_or_garbage_bearer_is_401(client: AsyncClient) -> None:
    assert (await client.get("/api/auth/me")).status_code == 401
    r = await client.get("/api/auth/me", headers={"Authorization": "Bearer not.a.jwt"})
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"
