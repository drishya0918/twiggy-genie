from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from twiggy_api.db.models import User
from twiggy_api.seed.demo import DEMO_ACCOUNTS, DEMO_PASSWORD, seed_demo_accounts

pytestmark = pytest.mark.db


async def _log_in(client: AsyncClient, email: str) -> dict[str, str]:
    r = await client.post("/api/auth/login", json={"email": email, "password": DEMO_PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def test_graders_can_log_in_and_every_boot_restores_the_profiles(
    client: AsyncClient, db: async_sessionmaker[AsyncSession], seeded: None
) -> None:
    async with db.begin() as session:
        await seed_demo_accounts(session)
    for account in DEMO_ACCOUNTS:
        auth = await _log_in(client, account.email)
        profile = (await client.get("/api/profile", headers=auth)).json()
        assert (profile["diet"], profile["city"]) == (account.diet.value, account.city)
        assert profile["allergens"] == list(account.allergens)
        assert profile["default_address"]["city"] == account.city

    auth = await _log_in(client, DEMO_ACCOUNTS[0].email)
    await client.patch("/api/profile", json={"diet": "nonveg", "allergens": []}, headers=auth)
    async with db.begin() as session:
        await seed_demo_accounts(session)
        emails = [a.email for a in DEMO_ACCOUNTS]
        count = await session.scalar(select(func.count(User.id)).where(User.email.in_(emails)))
    assert count == len(DEMO_ACCOUNTS)
    assert (await client.get("/api/profile", headers=auth)).json()["diet"] == "veg"
