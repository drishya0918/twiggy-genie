import pytest
from httpx import AsyncClient

from tests.orders.test_orders import Db, _place, _preview, _ready
from twiggy_api.memory.profile import TasteProfile

pytestmark = pytest.mark.db
_URL = "/api/profile/taste"


@pytest.mark.usefixtures("always_open")
async def test_profile_reflects_placed_order_and_ignores_cancelled_order(
    client: AsyncClient, db: Db
) -> None:
    auth = await _ready(client, db)
    preview = await _preview(client, auth)
    order = await _place(client, auth, preview["confirmation_id"])
    assert order.status_code == 201, order.text
    placed = order.json()
    response = await client.get(_URL, headers=auth)
    assert response.status_code == 200, response.text
    profile = TasteProfile.model_validate(response.json())
    assert profile.orders == 1
    assert profile.favourite_dishes[0].dish_id == placed["items"][0]["dish_id"]
    assert profile.favourite_restaurants[0].id == placed["restaurant_id"]
    assert sum(profile.cuisines.values()) == pytest.approx(1.0)
    assert profile.average_spice is not None
    assert profile.usual is None

    cancelled = await client.post(f"/api/orders/{placed['order_id']}/cancel", headers=auth)
    assert cancelled.status_code == 200, cancelled.text
    response = await client.get(_URL, headers=auth)
    assert response.status_code == 200, response.text
    assert TasteProfile.model_validate(response.json()) == TasteProfile()


@pytest.mark.usefixtures("always_open")
async def test_profile_is_private(client: AsyncClient, db: Db) -> None:
    owner = await _ready(client, db)
    other = await _ready(client, db)
    preview = await _preview(client, owner)
    placed = await _place(client, owner, preview["confirmation_id"])
    assert placed.status_code == 201, placed.text
    response = await client.get(_URL, headers=other)
    assert response.status_code == 200, response.text
    assert TasteProfile.model_validate(response.json()) == TasteProfile()
    assert (await client.get(_URL)).status_code == 401
