"""Migrations are the schema's source of truth: upgrade → models match → downgrade → upgrade."""

from __future__ import annotations

import os

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine

from twiggy_api.db import models  # noqa: F401
from twiggy_api.db.base import Base

pytestmark = pytest.mark.db


def _cfg() -> Config:
    cfg = Config("alembic.ini")
    cfg.attributes["url"] = os.environ["TEST_DATABASE_URL"]
    return cfg


def test_upgrade_matches_models_and_round_trips() -> None:
    cfg = _cfg()
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")

    sync_url = os.environ["TEST_DATABASE_URL"].replace("+asyncpg", "+psycopg")
    engine = create_engine(sync_url)
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    engine.dispose()
    assert diff == [], f"models and migrations disagree: {diff}"

    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
