from datetime import time

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tests.helpers import eval_bearer
from twiggy_api.db.models import Dish, OpeningHours, Restaurant, VegType

pytestmark = pytest.mark.db


@pytest.fixture
async def available_dishes(db: async_sessionmaker[AsyncSession], seeded: None) -> list[Dish]:
    async with db.begin() as session:
        dishes = list(
            await session.scalars(
                select(Dish).join(Restaurant).where(Restaurant.is_open.is_(True)).order_by(Dish.id)
            )
        )
        await session.execute(
            update(OpeningHours).values(opens_at=time.min, closes_at=time.min, weekday=None)
        )
    return dishes


def assert_error(response: Response, status: int, code: str) -> None:
    assert response.status_code == status, response.text
    assert response.json()["error"]["code"] == code
    assert response.json()["error"]["hint"]


async def test_round_trip_and_events(client: AsyncClient, available_dishes: list[Dish]) -> None:
    dish = available_dishes[0]
    headers = await eval_bearer(client, diet="nonveg", city="bengaluru")
    response = await client.post("/api/cart/items", headers=headers, json={"dish_id": dish.id})
    assert response.status_code == 200, response.text
    cart = response.json()
    assert cart["item_count"] == 1
    assert cart["pricing"]["items_subtotal_paise"] == dish.price_inr * 100
    assert cart["pricing"]["total_paise"] > dish.price_inr * 100

    response = await client.post("/api/cart/items", headers=headers, json={"dish_id": dish.id})
    assert response.status_code == 200, response.text
    assert response.json()["items"][0]["quantity"] == 2

    url = f"/api/cart/items/{dish.id}"
    response = await client.patch(url, headers=headers, json={"quantity": 3})
    assert response.status_code == 200, response.text
    assert response.json()["items"][0]["quantity"] == 3
    response = await client.delete(url, headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["items"] == []
    assert response.json()["restaurant"] is None
    assert response.json()["pricing"]["total_paise"] == 0
    events = (await client.get("/api/cart/events", headers=headers)).json()
    assert [event["seq"] for event in events] == [1, 2, 3, 4]
    assert [event["type"] for event in events] == [
        "item_added",
        "item_added",
        "quantity_set",
        "item_removed",
    ]


async def test_restaurant_and_quantity_limits(
    client: AsyncClient, available_dishes: list[Dish]
) -> None:
    first = available_dishes[0]
    same = [dish for dish in available_dishes if dish.restaurant_id == first.restaurant_id]
    other = next(dish for dish in available_dishes if dish.restaurant_id != first.restaurant_id)
    headers = await eval_bearer(client, diet="nonveg")
    for dish in same[:2]:
        response = await client.post(
            "/api/cart/items", headers=headers, json={"dish_id": dish.id, "quantity": 20}
        )
        assert response.status_code == 200, response.text

    response = await client.post("/api/cart/items", headers=headers, json={"dish_id": other.id})
    assert_error(response, 409, "CART_RESTAURANT_MISMATCH")
    details = response.json()["error"]["details"]
    assert details["cart_restaurant"]["id"] == first.restaurant_id
    assert details["dish_restaurant"]["id"] == other.restaurant_id

    response = await client.post("/api/cart/items", headers=headers, json={"dish_id": first.id})
    assert_error(response, 422, "QUANTITY_LIMIT")
    response = await client.post(
        "/api/cart/items", headers=headers, json={"dish_id": same[2].id, "quantity": 11}
    )
    assert_error(response, 422, "QUANTITY_LIMIT")
    response = await client.patch(
        f"/api/cart/items/{first.id}", headers=headers, json={"quantity": 0}
    )
    assert response.status_code == 200, response.text
    assert response.json()["item_count"] == 20


async def test_closed_restaurant(
    client: AsyncClient, db: async_sessionmaker[AsyncSession], seeded: None
) -> None:
    async with db() as session:
        dish = await session.scalar(
            select(Dish).join(Restaurant).where(Restaurant.is_open.is_(False)).limit(1)
        )
    assert dish is not None
    headers = await eval_bearer(client, diet="nonveg")
    response = await client.post("/api/cart/items", headers=headers, json={"dish_id": dish.id})
    assert_error(response, 409, "RESTAURANT_CLOSED")
    assert response.json()["error"]["details"]["next_opens_at"] is None


@pytest.mark.parametrize(
    ("diet", "allergens", "rule"), [("veg", [], "diet"), ("nonveg", ["peanut"], "allergen")]
)
async def test_policy_blocks_without_adding(
    client: AsyncClient,
    available_dishes: list[Dish],
    diet: str,
    allergens: list[str],
    rule: str,
) -> None:
    if rule == "diet":
        dish = next(dish for dish in available_dishes if dish.veg_type == VegType.NONVEG)
    else:
        dish = next(dish for dish in available_dishes if "peanut" in dish.allergens)
    headers = await eval_bearer(client, diet=diet, allergens=allergens, city="bengaluru")
    response = await client.post("/api/cart/items", headers=headers, json={"dish_id": dish.id})
    assert_error(response, 422, "POLICY_BLOCKED")
    details = response.json()["error"]["details"]
    assert details["dish_id"] == dish.id
    assert any(violation["rule"] == rule for violation in details["violations"])
    cart = (await client.get("/api/cart", headers=headers)).json()
    assert cart["items"] == []
    assert cart["version"] == 0


async def test_undo_clear_and_user_isolation(
    client: AsyncClient, available_dishes: list[Dish]
) -> None:
    first = available_dishes[0]
    second = next(
        dish
        for dish in available_dishes
        if dish.restaurant_id == first.restaurant_id and dish.id != first.id
    )
    a = await eval_bearer(client, diet="nonveg")
    b = await eval_bearer(client, diet="nonveg")
    assert_error(await client.post("/api/cart/undo", headers=a), 409, "NOTHING_TO_UNDO")
    previous = []
    for dish in (first, second):
        response = await client.post(
            "/api/cart/items", headers=a, json={"dish_id": dish.id, "quantity": 2}
        )
        assert response.status_code == 200, response.text
        previous.append(response.json())

    b_empty = (await client.get("/api/cart", headers=b)).json()
    assert b_empty["items"] == []
    assert b_empty["id"] != previous[-1]["id"]
    assert (await client.get("/api/cart/events", headers=b)).json() == []
    response = await client.post("/api/cart/items", headers=b, json={"dish_id": second.id})
    assert response.status_code == 200, response.text
    b_cart = response.json()

    cleared = await client.delete("/api/cart", headers=a)
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["items"] == []
    for version, expected in enumerate(reversed(previous), start=4):
        response = await client.post("/api/cart/undo", headers=a)
        assert response.status_code == 200, response.text
        restored = response.json()
        assert restored.pop("version") == version
        assert restored == {key: value for key, value in expected.items() if key != "version"}
    response = await client.post("/api/cart/undo", headers=a)
    assert response.status_code == 200, response.text
    assert response.json()["items"] == []
    assert_error(await client.post("/api/cart/undo", headers=a), 409, "NOTHING_TO_UNDO")
    events = (await client.get("/api/cart/events", headers=a)).json()
    assert [event["seq"] for event in events] == list(range(1, 7))
    assert [event["payload"]["reverted_seq"] for event in events[-3:]] == [3, 2, 1]
    assert (await client.get("/api/cart", headers=b)).json() == b_cart


async def test_profile_change_blocks_increases_and_undo_restore(
    client: AsyncClient, available_dishes: list[Dish]
) -> None:
    dish = next(dish for dish in available_dishes if dish.veg_type == VegType.NONVEG)
    headers = await eval_bearer(client, diet="nonveg", budget=1)
    response = await client.post("/api/cart/items", headers=headers, json={"dish_id": dish.id})
    assert response.status_code == 200, response.text
    assert response.json()["over_budget"]

    response = await client.patch("/api/profile", headers=headers, json={"diet": "veg"})
    assert response.status_code == 200, response.text
    cart = (await client.get("/api/cart", headers=headers)).json()
    assert cart["blocked_items"] == [dish.id]
    assert not cart["items"][0]["verdict"]["allowed"]

    url = f"/api/cart/items/{dish.id}"
    response = await client.patch(url, headers=headers, json={"quantity": 2})
    assert_error(response, 422, "POLICY_BLOCKED")
    response = await client.delete(url, headers=headers)
    assert response.status_code == 200, response.text
    response = await client.post("/api/cart/undo", headers=headers)
    assert_error(response, 422, "POLICY_BLOCKED")
    cart = (await client.get("/api/cart", headers=headers)).json()
    assert cart["items"] == []
    assert cart["version"] == 2
