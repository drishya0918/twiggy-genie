"""Cross-user isolation: user A can never read or change user B's data.

Two layers: (1) a structural check over the route table, so a new endpoint that forgets
auth fails CI the day it's added; (2) behavioural A-vs-B checks on every user-owned
resource that exists today (extended as carts and orders land on Day 2).
"""

from __future__ import annotations

import re

import pytest
from httpx import AsyncClient

from tests.helpers import eval_bearer
from twiggy_api.main import create_app

# Routes that are public on purpose. Anything else must reject anonymous callers.
PUBLIC = {
    ("GET", "/healthz"),
    ("POST", "/api/auth/signup"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/refresh"),
    ("POST", "/api/auth/logout"),
    ("POST", "/api/eval/token"),
    ("GET", "/api/restaurants"),
    ("GET", "/api/dishes/search"),
    ("GET", "/api/restaurants/{restaurant_id}/menu"),  # anonymous allowed, no verdicts
    # Friends join a group order without an account: the unguessable link is the key. It
    # shows first names only (see tests/groups).
    ("GET", "/api/groups/join/{code}"),
    ("POST", "/api/groups/join/{code}"),
    # A friend's own share, by the random id only they were given.
    ("GET", "/api/groups/join/{code}/share/{member_id}"),
}


def _routes() -> list[tuple[str, str]]:
    # The OpenAPI schema lists every route, however routers are nested.
    paths = create_app().openapi()["paths"]
    return sorted((m.upper(), path) for path, ops in paths.items() for m in ops)


def test_public_allowlist_has_no_stale_entries() -> None:
    assert set(PUBLIC) <= set(_routes()), "PUBLIC lists a route that no longer exists"


@pytest.mark.db
@pytest.mark.parametrize(("method", "path"), [r for r in _routes() if r not in PUBLIC])
async def test_every_private_route_rejects_anonymous(
    client: AsyncClient, method: str, path: str
) -> None:
    concrete = re.sub(r"\{[^}]+\}", "00000000-0000-0000-0000-000000000000", path)
    r = await client.request(method, concrete, json={})
    assert r.status_code == 401, f"{method} {path} answered {r.status_code} without auth"


@pytest.mark.db
async def test_profile_and_identity_are_per_user(client: AsyncClient) -> None:
    a = await eval_bearer(client, diet="jain", allergens=["peanut"], city="Mumbai")
    b = await eval_bearer(client, diet="nonveg", allergens=[], city="Delhi")

    pa = (await client.get("/api/profile", headers=a)).json()
    pb = (await client.get("/api/profile", headers=b)).json()
    assert pa["diet"] == "jain"
    assert pb["diet"] == "nonveg"

    await client.patch("/api/profile", json={"diet": "veg"}, headers=b)
    assert (await client.get("/api/profile", headers=a)).json()["diet"] == "jain"

    me_a = (await client.get("/api/auth/me", headers=a)).json()["id"]
    me_b = (await client.get("/api/auth/me", headers=b)).json()["id"]
    assert me_a != me_b


@pytest.mark.db
async def test_addresses_cannot_be_deleted_across_users(client: AsyncClient) -> None:
    a = await eval_bearer(client, diet="veg", city="Pune")
    b = await eval_bearer(client, diet="veg", city="Pune")
    created = await client.post(
        "/api/profile/addresses",
        json={"label": "Home", "line": "12 FC Road", "city": "Pune", "make_default": True},
        headers=a,
    )
    assert created.status_code == 201, created.text
    addr_id = created.json()["id"]

    assert (await client.delete(f"/api/profile/addresses/{addr_id}", headers=b)).status_code == 404
    lines_b = [x["line"] for x in (await client.get("/api/profile", headers=b)).json()["addresses"]]
    assert "12 FC Road" not in lines_b
    lines_a = [x["line"] for x in (await client.get("/api/profile", headers=a)).json()["addresses"]]
    assert "12 FC Road" in lines_a


@pytest.mark.db
async def test_api_tokens_are_invisible_across_users(client: AsyncClient) -> None:
    a = await eval_bearer(client, diet="veg")
    b = await eval_bearer(client, diet="veg")
    tid = (await client.post("/api/tokens", json={"name": "A's laptop"}, headers=a)).json()["id"]
    assert all(t["id"] != tid for t in (await client.get("/api/tokens", headers=b)).json())
    assert (await client.delete(f"/api/tokens/{tid}", headers=b)).status_code == 404
