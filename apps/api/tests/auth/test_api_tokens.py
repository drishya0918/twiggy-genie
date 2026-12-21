from __future__ import annotations

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.db


async def _login(client: AsyncClient, email: str) -> dict[str, str]:
    creds = {"email": email, "password": "tandoori-sunset-42"}
    r = await client.post("/api/auth/signup", json=creds)
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def test_create_use_list_revoke(client: AsyncClient) -> None:
    auth = await _login(client, "mcp@example.com")
    created = await client.post("/api/tokens", json={"name": "Claude Desktop"}, headers=auth)
    assert created.status_code == 201
    body = created.json()
    token = body["token"]
    assert token.startswith(body["prefix"] + "_")

    bearer = {"Authorization": f"Bearer {token}"}
    me = await client.get("/api/auth/me", headers=bearer)
    assert me.status_code == 200
    assert me.json()["email"] == "mcp@example.com"

    listed = (await client.get("/api/tokens", headers=auth)).json()
    assert [t["id"] for t in listed] == [body["id"]]
    assert "token" not in listed[0]  # plaintext is never shown again

    assert (await client.delete(f"/api/tokens/{body['id']}", headers=auth)).status_code == 204
    assert (await client.get("/api/auth/me", headers=bearer)).status_code == 401


async def test_cannot_revoke_someone_elses_token(client: AsyncClient) -> None:
    a = await _login(client, "a@example.com")
    b = await _login(client, "b@example.com")
    tid = (await client.post("/api/tokens", json={}, headers=a)).json()["id"]
    r = await client.delete(f"/api/tokens/{tid}", headers=b)
    assert r.status_code == 404


async def test_forged_token_rejected(client: AsyncClient) -> None:
    r = await client.get("/api/auth/me", headers={"Authorization": "Bearer tg_deadbeef_forged"})
    assert r.status_code == 401
