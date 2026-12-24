"""Shared accounts for graders. Their password is public on purpose: it is in the README.

Every boot puts the profiles back as they were, so a grader who edits one doesn't surprise
the next. Like other test users, they may order outside opening hours.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy_api.auth.passwords import hash_password, verify_password
from twiggy_api.commerce.search import CITY_CENTROIDS
from twiggy_api.db.models import Address, Diet, Profile, User

DEMO_PASSWORD = "taste-of-twiggy"  # noqa: S105 (public by design)


@dataclass(frozen=True)
class DemoAccount:
    email: str
    name: str
    diet: Diet
    allergens: tuple[str, ...]
    city: str
    budget_inr: int


DEMO_ACCOUNTS = (
    DemoAccount("veg.demo@example.com", "Asha", Diet.VEG, (), "Bengaluru", 500),
    DemoAccount("jain.demo@example.com", "Mahavir", Diet.JAIN, ("gluten",), "Mumbai", 600),
    DemoAccount(
        "allergy.demo@example.com", "Ravi", Diet.NONVEG, ("peanut", "shellfish"), "Chennai", 900
    ),
)


async def seed_demo_accounts(session: AsyncSession) -> int:
    """Create or restore each account. Safe to run on every boot."""
    for account in DEMO_ACCOUNTS:
        user = await session.scalar(select(User).where(User.email == account.email))
        if user is None:
            user = User(
                email=account.email, password_hash=hash_password(DEMO_PASSWORD), is_eval=True
            )
            session.add(user)
        elif not verify_password(DEMO_PASSWORD, user.password_hash):
            user.password_hash = hash_password(DEMO_PASSWORD)
        user.display_name = account.name
        user.is_eval = True
        await session.flush()

        profile = await session.get(Profile, user.id) or Profile(user_id=user.id)
        profile.diet = account.diet
        profile.allergens = list(account.allergens)
        profile.budget_inr = account.budget_inr
        profile.city = account.city
        session.add(profile)

        has_address = await session.scalar(select(Address.id).where(Address.user_id == user.id))
        if has_address is None:
            lat, lng = CITY_CENTROIDS[account.city.casefold()]
            line = f"{account.city} city centre"
            session.add(
                Address(
                    user_id=user.id, label="Demo", line=line, city=account.city, lat=lat, lng=lng
                )
            )
    return len(DEMO_ACCOUNTS)
