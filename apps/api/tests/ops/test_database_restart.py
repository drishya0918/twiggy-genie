"""When the database restarts, every open connection dies. Nobody should have to notice."""

from __future__ import annotations

import os

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from twiggy_api.db.engine import get_engine

pytestmark = pytest.mark.db
CUT_ALL = text(
    "SELECT count(pg_terminate_backend(pid)) FROM pg_stat_activity "
    "WHERE datname = current_database() AND application_name = 'restart-test' "
    "AND pid <> pg_backend_pid()"
)


async def test_the_app_reconnects_by_itself_after_the_database_drops_it() -> None:
    """The app's own engine and pool, exactly as production builds them."""
    engine = get_engine(os.environ["TEST_DATABASE_URL"])
    name = text("SET application_name = 'restart-test'")
    try:
        # Fill the pool with connections that have been used and returned.
        held = [await engine.connect() for _ in range(3)]
        for conn in held:
            await conn.execute(name)
            await conn.commit()
        cutter, *others = held
        assert (await cutter.scalar(CUT_ALL)) == len(others)
        with pytest.raises(DBAPIError):  # proof that they really were cut
            await others[0].scalar(text("SELECT 1"))
        for conn in held:
            await conn.close()

        for _ in range(5):
            async with engine.connect() as conn:
                assert await conn.scalar(text("SELECT 1")) == 1
    finally:
        await engine.dispose()
