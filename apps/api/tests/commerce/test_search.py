from datetime import datetime

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from twiggy_api.commerce.eta import estimate_eta
from twiggy_api.commerce.hours import IST, OpenStatus
from twiggy_api.commerce.search import (
    RestaurantQuery,
    RestaurantResult,
    decode_cursor,
    filter_and_rank,
    paginate,
)
from twiggy_api.errors import ApiError
from twiggy_api.seed.loader import DEFAULT_DATA_DIR, load_dataset, seed


def _result(id: str, name: str, price: int, rating: float, *, open: bool) -> RestaurantResult:
    return RestaurantResult(
        id=id,
        name=name,
        city="Pune",
        cuisine="North Indian",
        rating=rating,
        price_band=2,
        distance_km=0,
        eta=estimate_eta(prep_minutes=10, distance_km=0, city="Pune", hour_ist=12),
        open_status=OpenStatus(
            is_open=open, reason="open" if open else "closed_by_operator", next_opens_at=None
        ),
        veg_dish_count=1 if open else 0,
        min_dish_price_inr=price,
        flags=[],
    )


def test_restaurant_ranking_and_filters() -> None:
    results = [
        _result("R001", "Mango Cafe", 250, 3, open=True),
        _result("R002", "Cafe Mango", 100, 4.5, open=False),
        _result("R003", "Mango", 190, 4, open=True),
    ]
    assert [r.id for r in filter_and_rank(results, RestaurantQuery(q="mango"))] == [
        "R003",
        "R001",
        "R002",
    ]
    assert [r.id for r in filter_and_rank(results, RestaurantQuery(sort="price"))] == [
        "R002",
        "R003",
        "R001",
    ]
    query = RestaurantQuery(open_now=True, veg_only=True, max_price_inr=200, max_eta_minutes=14)
    assert [r.id for r in filter_and_rank(results, query)] == ["R003"]
    assert filter_and_rank(results, query.model_copy(update={"max_eta_minutes": 13})) == []


def test_cursor_round_trip_and_query_binding() -> None:
    results = [_result(f"R{i:03}", f"Place {i}", 100, 4, open=True) for i in (1, 2)]
    query = RestaurantQuery(limit=1)
    first = paginate(results, query, decode_cursor(query))
    assert first.next_cursor
    second_query = RestaurantQuery(limit=1, cursor=first.next_cursor)
    second = paginate(results, second_query, decode_cursor(second_query))
    assert [r.id for r in second.items] == ["R002"]
    assert second.next_cursor is None
    with pytest.raises(ApiError) as mismatch:
        decode_cursor(RestaurantQuery(limit=1, city="Delhi", cursor=first.next_cursor))
    assert mismatch.value.status == 400
    assert mismatch.value.code == "CURSOR_MISMATCH"
    with pytest.raises(ApiError) as invalid:
        decode_cursor(RestaurantQuery(cursor="!"))
    assert invalid.value.code == "INVALID_CURSOR"


@pytest.fixture
async def seeded(db: async_sessionmaker[AsyncSession]) -> None:
    async with db.begin() as session:
        await seed(session, load_dataset(DEFAULT_DATA_DIR))


@pytest.mark.db
async def test_restaurant_search_filters_and_paginates(client: AsyncClient, seeded: None) -> None:
    params = {"city": "pune", "sort": "rating", "min_rating": 3, "limit": 2, "veg_only": "true"}
    response = await client.get("/api/restaurants", params=params)
    assert response.status_code == 200
    first = response.json()
    items = first["items"]
    assert len(items) == 2
    assert items[0]["rating"] >= items[1]["rating"] >= 3
    assert all(item["city"] == "Pune" and item["veg_dish_count"] > 0 for item in items)
    assert all("description" not in item and item["distance_km"] >= 0 for item in items)
    assert first["next_cursor"]
    params["cursor"] = first["next_cursor"]
    response = await client.get("/api/restaurants", params=params)
    assert response.status_code == 200
    assert {item["id"] for item in items}.isdisjoint(
        item["id"] for item in response.json()["items"]
    )
    response = await client.get("/api/restaurants", params=params | {"city": "delhi"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "CURSOR_MISMATCH"


@pytest.mark.db
async def test_restaurant_operator_flag_and_eta(
    client: AsyncClient, seeded: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    class FixedClock(datetime):
        @classmethod
        def now(cls, tz: object = None) -> datetime:
            return datetime(2026, 12, 21, 12, tzinfo=IST)

    monkeypatch.setattr("twiggy_api.commerce.search.datetime", FixedClock)
    dataset = load_dataset(DEFAULT_DATA_DIR)
    closed = next(restaurant for restaurant in dataset.restaurants if not restaurant.is_open)
    params = {
        "city": closed.city,
        "cuisine": closed.cuisine,
        "lat": closed.lat,
        "lng": closed.lng,
        "limit": 50,
    }
    response = await client.get("/api/restaurants", params=params)
    assert response.status_code == 200
    item = next(item for item in response.json()["items"] if item["id"] == closed.id)
    assert item["distance_km"] == 0
    assert item["eta"]["p90_minutes"] >= item["eta"]["p50_minutes"]
    assert item["open_status"]["reason"] == "closed_by_operator"

    response = await client.get("/api/restaurants", params=params | {"open_now": "true"})
    assert response.status_code == 200
    assert all(item["open_status"]["is_open"] for item in response.json()["items"])
    assert all(item["id"] != closed.id for item in response.json()["items"])


@pytest.mark.db
async def test_dish_search_matches_misspelling(client: AsyncClient, seeded: None) -> None:
    response = await client.get(
        "/api/dishes/search", params={"q": "paneer tika", "veg_type": "veg", "limit": 20}
    )
    assert response.status_code == 200
    items = response.json()
    assert items
    assert any("paneer tikka" in item["name"].casefold() for item in items)
    assert all(item["veg_type"] == "veg" and item["match_score"] > 0 for item in items)
    scores = [item["match_score"] for item in items]
    assert scores == sorted(scores, reverse=True)


@pytest.mark.db
async def test_dish_search_filters_and_full_text(client: AsyncClient, seeded: None) -> None:
    data = load_dataset(DEFAULT_DATA_DIR)
    dish = data.dishes[0]
    restaurant = next(row for row in data.restaurants if row.id == dish.restaurant_id)
    response = await client.get(
        "/api/dishes/search",
        params={
            "q": " ".join(reversed(dish.name.split())),
            "city": restaurant.city.lower(),
            "veg_type": dish.veg_type,
            "restaurant_id": restaurant.id,
            "max_price_inr": dish.price,
            "max_spice": dish.spice_level,
            "limit": 50,
        },
    )
    assert response.status_code == 200
    items = response.json()
    assert any(item["id"] == dish.id and item["match_score"] == 1.0 for item in items)
    assert all(
        item["restaurant_id"] == restaurant.id
        and item["restaurant_name"] == restaurant.name
        and item["price_inr"] <= dish.price
        and item["spice_level"] <= dish.spice_level
        for item in items
    )


@pytest.mark.db
async def test_eta_filter_uses_the_fastest_matching_dish(client: AsyncClient, seeded: None) -> None:
    base = {"city": "Bengaluru", "veg_only": "true", "max_price_inr": 300, "limit": 50}
    everything = (await client.get("/api/restaurants", params=base)).json()["items"]
    assert any(i["fastest_eta"]["p50_minutes"] < i["eta"]["p50_minutes"] for i in everything), (
        "a quick dish should beat the median somewhere"
    )
    limit = min(i["fastest_eta"]["p50_minutes"] for i in everything)
    params = {**base, "max_eta_minutes": limit, "sort": "eta"}
    quick = (await client.get("/api/restaurants", params=params)).json()["items"]
    assert quick
    assert all(i["fastest_eta"]["p50_minutes"] <= limit for i in quick)
