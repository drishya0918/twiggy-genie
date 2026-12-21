"""Small helpers shared by API tests."""

from __future__ import annotations

from httpx import AsyncClient


async def eval_bearer(client: AsyncClient, **profile: object) -> dict[str, str]:
    r = await client.post("/api/eval/token", json=profile)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}
