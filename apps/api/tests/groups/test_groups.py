from __future__ import annotations

from typing import Any

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.db


async def host(client: AsyncClient, **profile: Any) -> dict[str, str]:
    body = {"diet": "nonveg", "allergens": [], "city": "Delhi", "budget": 5000, **profile}
    r = await client.post("/api/eval/token", json=body)
    return {"Authorization": f"Bearer {r.json()['token']}"}


async def open_group(client: AsyncClient, auth: dict[str, str]) -> str:
    r = await client.post("/api/groups", headers=auth)
    assert r.status_code == 200, r.text
    code: str = r.json()["code"]
    return code


async def join(client: AsyncClient, code: str, name: str, diet: str, *allergens: str) -> int:
    body = {"name": name, "diet": diet, "allergens": list(allergens)}
    return (await client.post(f"/api/groups/join/{code}", json=body)).status_code


async def test_a_group_gets_one_safe_dish_each(client: AsyncClient, always_open: None) -> None:
    auth = await host(client)
    code = await open_group(client, auth)
    assert await open_group(client, auth) == code, "asking twice keeps the same link"
    assert await join(client, code, "Asha", "jain") == 200
    assert await join(client, code, "Ravi", "nonveg", "groundnuts") == 200

    group = (await client.get("/api/groups/mine", headers=auth)).json()
    assert group["avoiding"] == ["peanut"]
    plan = (await client.post("/api/groups/mine/plan", headers=auth)).json()
    assert [p["member"] for p in plan["picks"]] == ["You", "Asha", "Ravi"]
    cart = (await client.get("/api/cart", headers=auth)).json()
    assert cart["item_count"] == 3
    assert cart["blocked_items"] == []
    assert all("peanut" not in i["allergens"] for i in cart["items"])


async def test_a_late_allergy_blocks_an_order_already_waiting_for_a_yes(
    client: AsyncClient, always_open: None
) -> None:
    auth = await host(client)
    code = await open_group(client, auth)
    await client.post("/api/groups/mine/plan", headers=auth)
    cart = (await client.get("/api/cart", headers=auth)).json()
    allergens = cart["items"][0]["allergens"]
    if not allergens:  # make sure the dish in the cart has something to be allergic to
        menu = await client.get(f"/api/restaurants/{cart['restaurant']['id']}/menu", headers=auth)
        dish = next(d for d in menu.json()["dishes"] if d["allergens"])
        added = await client.post("/api/cart/items", json={"dish_id": dish["id"]}, headers=auth)
        assert added.status_code == 200
        allergens = dish["allergens"]
    preview = (await client.post("/api/orders/preview", headers=auth)).json()
    assert await join(client, code, "Late Meera", "nonveg", allergens[0]) == 200
    body = {"confirmation_id": preview["confirmation_id"]}
    placed = await client.post("/api/orders", json=body, headers=auth)
    assert placed.status_code == 422
    assert placed.json()["error"]["code"] == "POLICY_BLOCKED"


async def test_placing_the_order_ends_the_group_and_forgets_the_friends(
    client: AsyncClient, always_open: None
) -> None:
    auth = await host(client)
    code = await open_group(client, auth)
    await join(client, code, "Asha", "veg", "egg")
    await client.post("/api/groups/mine/plan", headers=auth)
    preview = (await client.post("/api/orders/preview", headers=auth)).json()
    body = {"confirmation_id": preview["confirmation_id"]}
    placed = await client.post("/api/orders", json=body, headers=auth)
    assert placed.status_code in (200, 201), placed.text
    assert (await client.get("/api/groups/mine", headers=auth)).json() is None
    assert await join(client, code, "Too Late", "veg") == 404


async def test_the_link_never_reveals_diets_or_allergies(client: AsyncClient, seeded: None) -> None:
    code = await open_group(client, await host(client, allergens=["egg"]))
    await join(client, code, "Asha", "jain", "peanut")
    seen = (await client.get(f"/api/groups/join/{code}")).json()
    assert seen == {"host": "A friend", "names": ["Asha"]}


async def test_groups_are_private_to_their_host(client: AsyncClient, seeded: None) -> None:
    mine, other = await host(client), await host(client)
    code = await open_group(client, mine)
    await join(client, code, "Asha", "veg")
    member = (await client.get("/api/groups/mine", headers=mine)).json()["members"][0]["id"]
    assert (await client.get("/api/groups/mine", headers=other)).json() is None
    gone = await client.delete(f"/api/groups/mine/members/{member}", headers=other)
    assert gone.status_code == 404
    assert (await client.delete(f"/api/groups/mine/members/{member}", headers=mine)).is_success
    assert (await client.get("/api/groups/mine", headers=mine)).json()["members"] == []
    assert (await client.get("/api/groups/mine")).status_code == 401


async def test_bad_joins(client: AsyncClient, seeded: None) -> None:
    code = await open_group(client, await host(client))
    assert await join(client, code, "  ", "veg") == 422
    assert await join(client, code, "Asha", "carnivore") == 422
    assert await join(client, code, "Asha", "veg", "xyzzy") == 422
    assert await join(client, "AAAAAAAAAAAAAA", "Asha", "veg") == 404
    for n in range(9):
        assert await join(client, code, f"Friend {n}", "veg") == 200
    assert await join(client, code, "One more", "veg") == 409


async def test_the_split_adds_up_and_friends_see_only_their_own(
    client: AsyncClient, always_open: None
) -> None:
    auth = await host(client)
    code = await open_group(client, auth)
    ids = []
    for name in ("Asha", "Ravi"):
        body = {"name": name, "diet": "veg", "allergens": []}
        ids.append((await client.post(f"/api/groups/join/{code}", json=body)).json()["member_id"])
    waiting = (await client.get(f"/api/groups/join/{code}/share/{ids[0]}")).json()
    assert waiting == {"restaurant": None, "dish": None, "total_paise": None}

    await client.post("/api/groups/mine/plan", headers=auth)
    preview = (await client.post("/api/orders/preview", headers=auth)).json()
    shares = preview["shares"]
    assert [s["name"] for s in shares] == ["You", "Asha", "Ravi"]
    assert sum(s["total_paise"] for s in shares) == preview["pricing"]["total_paise"]
    seen = (await client.get(f"/api/groups/join/{code}/share/{ids[1]}")).json()
    assert (seen["dish"], seen["total_paise"]) == (shares[2]["dish"], shares[2]["total_paise"])
    stranger = "00000000-0000-0000-0000-000000000000"
    assert (await client.get(f"/api/groups/join/{code}/share/{stranger}")).status_code == 404

    body = {"confirmation_id": preview["confirmation_id"]}
    order = (await client.post("/api/orders", json=body, headers=auth)).json()
    assert order["shares"] == shares, "the split outlives the group"
    assert "allergens" not in str(order["shares"])
