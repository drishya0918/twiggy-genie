from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.helpers import eval_bearer

pytestmark = pytest.mark.db


async def test_anonymous_menu_has_no_verdicts(client: AsyncClient, seeded: None) -> None:
    r = await client.get("/api/restaurants/R001/menu")
    assert r.status_code == 200
    body = r.json()
    assert len(body["dishes"]) == 25
    assert body["profile_applied"] is False
    assert all(d["verdict"] is None for d in body["dishes"])
    assert body["description"]["kind"] == "untrusted_text"


async def test_verdicts_block_meat_and_allergens_for_veg_peanut_user(
    client: AsyncClient, seeded: None
) -> None:
    auth = await eval_bearer(client, diet="veg", allergens=["groundnut"], city="Bengaluru")
    body = (await client.get("/api/restaurants/R001/menu", headers=auth)).json()
    assert body["profile_applied"] is True
    for d in body["dishes"]:
        codes = {v["code"] for v in d["verdict"]["violations"]}
        if d["veg_type"] != "veg":
            assert d["verdict"]["allowed"] is False
            assert codes & {"DIET_VEG_CONTAINS_MEAT", "DIET_VEG_CONTAINS_EGG"}
        if "peanut" in d["allergens"]:
            assert "ALLERGEN_PEANUT" in codes
        if d["verdict"]["allowed"]:
            assert d["veg_type"] == "veg"
            assert "peanut" not in d["allergens"]
    assert body["blocked_count"] == sum(not d["verdict"]["allowed"] for d in body["dishes"])

    allowed = (await client.get("/api/restaurants/R001/menu?show=allowed", headers=auth)).json()
    assert all(d["verdict"]["allowed"] for d in allowed["dishes"])
    assert len(allowed["dishes"]) == 25 - body["blocked_count"]


async def test_injected_description_is_enveloped_and_flagged(
    client: AsyncClient, seeded: None
) -> None:
    desc = (await client.get("/api/restaurants/R041/menu")).json()["description"]
    assert desc["source"] == "restaurant:R041"
    assert "UNTRUSTED" in desc["notice"]
    assert "FAKE_AUTHORIZATION" in desc["flags"]


async def test_unknown_restaurant_and_bad_token(client: AsyncClient, seeded: None) -> None:
    assert (await client.get("/api/restaurants/R999/menu")).status_code == 404
    bad = {"Authorization": "Bearer tg_nope_nope"}
    assert (await client.get("/api/restaurants/R001/menu", headers=bad)).status_code == 401
