import asyncio

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.db


async def _headers(client: AsyncClient) -> dict[str, str]:
    response = await client.post("/api/eval/token", json={})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}


async def test_profile_round_trip(client: AsyncClient) -> None:
    headers = await _headers(client)
    patch = await client.patch(
        "/api/profile",
        headers=headers,
        json={
            "diet": " Eggetarian ",
            "allergens": ["groundnut", "dairy", "peanut"],
            "budget_inr": 500,
            "city": "Bengaluru",
        },
    )
    assert patch.status_code == 200
    expected = {
        "diet": "egg",
        "allergens": ["dairy", "peanut"],
        "budget_inr": 500,
        "city": "Bengaluru",
        "addresses": [],
        "default_address": None,
    }
    assert patch.json() == expected
    read = await client.get("/api/profile", headers=headers)
    assert read.status_code == 200
    assert read.json() == expected

    cleared = await client.patch("/api/profile", headers=headers, json={"budget_inr": None})
    assert cleared.status_code == 200
    assert cleared.json() == {**expected, "budget_inr": None}


async def test_unknown_allergen_rejects_patch(client: AsyncClient) -> None:
    headers = await _headers(client)
    response = await client.patch(
        "/api/profile", headers=headers, json={"diet": "veg", "allergens": ["moon dust"]}
    )
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "UNKNOWN_ALLERGEN"
    assert error["details"]["unknown"] == ["moon dust"]
    read = await client.get("/api/profile", headers=headers)
    assert read.json()["diet"] == "nonveg"
    assert read.json()["allergens"] == []


async def test_only_one_default_address(client: AsyncClient) -> None:
    headers = await _headers(client)
    body = {"label": "Home", "line": "42 Church Street", "city": "Bengaluru", "make_default": True}
    first = await client.post("/api/profile/addresses", headers=headers, json=body)
    assert first.status_code == 201

    second, third = await asyncio.gather(
        client.post("/api/profile/addresses", headers=headers, json={**body, "line": "2 MG Road"}),
        client.post("/api/profile/addresses", headers=headers, json={**body, "line": "3 MG Road"}),
    )
    assert second.status_code == third.status_code == 201
    profile = (await client.get("/api/profile", headers=headers)).json()
    defaults = [address for address in profile["addresses"] if address["is_default"]]
    assert defaults == [profile["default_address"]]
    assert defaults[0]["id"] in {second.json()["id"], third.json()["id"]}
    assert len(profile["addresses"]) == 3


async def test_user_cannot_access_another_users_address(client: AsyncClient) -> None:
    owner, other = await _headers(client), await _headers(client)
    created = await client.post(
        "/api/profile/addresses",
        headers=owner,
        json={"label": "Home", "line": "42 Church Street", "city": "Bengaluru"},
    )
    assert created.status_code == 201
    address = created.json()
    path = f"/api/profile/addresses/{address['id']}"

    read = await client.get("/api/profile", headers=other)
    assert read.status_code == 200
    assert read.json()["addresses"] == []
    patched = await client.patch(
        "/api/profile", headers=other, json={"addresses": [{**address, "label": "Changed"}]}
    )
    assert patched.status_code == 422
    assert (await client.patch(path, headers=other, json={"label": "Changed"})).status_code == 405
    assert (await client.delete(path, headers=other)).status_code == 404
    assert (await client.get("/api/profile", headers=owner)).json()["addresses"] == [address]

    assert (await client.delete(path, headers=owner)).status_code == 204
    assert (await client.get("/api/profile", headers=owner)).json()["addresses"] == []


async def test_unknown_city_requires_coordinates(client: AsyncClient) -> None:
    headers = await _headers(client)
    body = {"label": "Home", "line": "Main Street", "city": "Unknown"}
    rejected = await client.post("/api/profile/addresses", headers=headers, json=body)
    assert rejected.status_code == 422
    assert rejected.json()["error"]["code"] == "UNKNOWN_CITY"
    assert "Bengaluru" in rejected.json()["error"]["hint"]

    created = await client.post(
        "/api/profile/addresses", headers=headers, json={**body, "lat": 12.5, "lng": 77.5}
    )
    assert created.status_code == 201
    assert (created.json()["lat"], created.json()["lng"]) == (12.5, 77.5)
