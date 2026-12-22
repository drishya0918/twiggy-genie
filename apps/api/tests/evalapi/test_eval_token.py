from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from twiggy_api.db.models import Address, Diet, Profile

pytestmark = pytest.mark.db


async def test_contract_creates_fresh_user_with_profile(
    client: AsyncClient, db: async_sessionmaker[AsyncSession]
) -> None:
    body = {
        "diet": "eggetarian",
        "allergens": ["groundnut", "dairy"],
        "city": "Bengaluru",
        "budget": 500,
    }
    r = await client.post("/api/eval/token", json=body)
    assert r.status_code == 200, r.text
    token = r.json()["token"]
    assert set(r.json()) == {"token"}

    me = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    async with db() as s:
        prof = await s.scalar(select(Profile).where(Profile.user_id == me.json()["id"]))
        assert prof is not None
        assert prof.diet is Diet.EGG
        assert prof.allergens == ["dairy", "peanut"]
        assert prof.budget_inr == 500
        assert prof.city == "Bengaluru"
        addr = await s.scalar(select(Address).where(Address.user_id == prof.user_id))
        assert addr is not None


async def test_every_call_is_a_fresh_user(client: AsyncClient) -> None:
    ids = set()
    for _ in range(3):
        t = (await client.post("/api/eval/token", json={"diet": "veg"})).json()["token"]
        me = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {t}"})
        ids.add(me.json()["id"])
    assert len(ids) == 3


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg"])
async def test_all_contract_diets_accepted(client: AsyncClient, diet: str) -> None:
    r = await client.post("/api/eval/token", json={"diet": diet, "allergens": [], "city": "Pune"})
    assert r.status_code == 200


async def test_bad_diet_and_unknown_allergen_rejected(client: AsyncClient) -> None:
    assert (await client.post("/api/eval/token", json={"diet": "keto"})).status_code == 422
    r = await client.post("/api/eval/token", json={"diet": "veg", "allergens": ["kryptonite"]})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "UNKNOWN_ALLERGEN"
