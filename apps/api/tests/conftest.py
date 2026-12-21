"""Shared fixtures. DB tests run against TEST_DATABASE_URL and skip cleanly without it."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
USER_TABLES = "users"  # TRUNCATE ... CASCADE reaches every user-owned table


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    if TEST_DATABASE_URL:
        return
    skip = pytest.mark.skip(reason="TEST_DATABASE_URL not set (CI always sets it)")
    for item in items:
        if "db" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(scope="session")
def migrated() -> None:
    from alembic import command
    from alembic.config import Config

    assert TEST_DATABASE_URL
    cfg = Config("alembic.ini")
    cfg.attributes["url"] = TEST_DATABASE_URL
    command.upgrade(cfg, "head")


@pytest_asyncio.fixture(scope="session")
async def engine(migrated: None) -> AsyncIterator[AsyncEngine]:
    assert TEST_DATABASE_URL
    eng = create_async_engine(TEST_DATABASE_URL)
    yield eng
    await eng.dispose()


@pytest_asyncio.fixture
async def db(engine: AsyncEngine) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {USER_TABLES} RESTART IDENTITY CASCADE"))
    yield async_sessionmaker(engine, expire_on_commit=False)


@pytest_asyncio.fixture
async def client(db: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncClient]:
    from twiggy_api.db.engine import get_session
    from twiggy_api.main import create_app

    app = create_app()

    async def _session() -> AsyncIterator[AsyncSession]:
        async with db() as session:
            try:
                yield session
                await session.commit()
            except BaseException:
                await session.rollback()
                raise

    app.dependency_overrides[get_session] = _session
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest_asyncio.fixture
async def seeded(db: async_sessionmaker[AsyncSession]) -> None:
    """Catalogue loaded from the pinned dataset (idempotent upsert, so cheap to repeat)."""
    from twiggy_api.seed.loader import DEFAULT_DATA_DIR, load_dataset, seed

    async with db.begin() as session:
        await seed(session, load_dataset(DEFAULT_DATA_DIR))
