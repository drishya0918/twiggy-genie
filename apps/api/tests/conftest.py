"""Shared fixtures. DB tests run against TEST_DATABASE_URL and skip cleanly without it."""

from __future__ import annotations

import os

import pytest

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    if TEST_DATABASE_URL:
        return
    skip = pytest.mark.skip(reason="TEST_DATABASE_URL not set (CI always sets it)")
    for item in items:
        if "db" in item.keywords:
            item.add_marker(skip)
