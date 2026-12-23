"""Shared fixtures. DB tests run against TEST_DATABASE_URL and skip cleanly without it."""

from __future__ import annotations

import asyncio
import os
import socket
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
import uvicorn
from fastapi import FastAPI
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


@pytest_asyncio.fixture
async def always_open(db: async_sessionmaker[AsyncSession], seeded: None) -> None:
    """Give every restaurant 24h hours so tests pass at any time of day. The operator's
    is_open flag is untouched; the next `seeded` run restores the real hours."""
    async with db.begin() as session:
        await session.execute(
            text("UPDATE opening_hours SET opens_at='00:00', closes_at='00:00', weekday=NULL")
        )


@pytest_asyncio.fixture
async def live_app(
    db: async_sessionmaker[AsyncSession], always_open: None
) -> AsyncIterator[tuple[FastAPI, str]]:
    """The app on a real port, for streaming and for MCP clients."""
    from twiggy_api.db.engine import get_session
    from twiggy_api.main import create_app
    from twiggy_api.mcp_server.context import use_session_factory

    app = create_app()

    async def _session() -> AsyncIterator[AsyncSession]:
        async with db.begin() as session:
            yield session

    app.dependency_overrides[get_session] = _session
    use_session_factory(db)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    task = asyncio.create_task(server.serve(sockets=[sock]))
    while not server.started:
        assert not task.done(), "server failed to start"
        await asyncio.sleep(0.02)
    yield app, f"http://127.0.0.1:{sock.getsockname()[1]}"
    server.should_exit = True
    await task
    use_session_factory(None)


@pytest.fixture
def base_url(live_app: tuple[FastAPI, str]) -> str:
    return live_app[1]
