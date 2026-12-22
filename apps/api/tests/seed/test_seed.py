import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from twiggy_api.commerce.hours import parse_open_hours
from twiggy_api.db.models import Dish, OpeningHours, Restaurant
from twiggy_api.policy.ontology import CANONICAL, dish_allergens
from twiggy_api.seed.loader import (
    DEFAULT_DATA_DIR,
    DatasetError,
    build_dish_row,
    build_restaurant_row,
    load_dataset,
    seed,
    validate_dataset,
)

FLAGGED = {"R023", "R041", "R058", "R096", "R111", "R118"}


def test_validation_reports_multiple_rows_and_fields() -> None:
    restaurant = {
        "id": "R001",
        "name": "Cafe",
        "city": "Pune",
        "cuisine": "Cafe",
        "description": "",
        "lat": 18.5,
        "lng": 73.8,
        "rating": 6,
        "price_band": "2",
        "open_hours": "25:00-00:00",
        "is_open": True,
    }
    dish = {
        "id": "D0001",
        "restaurant_id": "R002",
        "name": "Omelette",
        "veg_type": "egg",
        "jain_friendly": True,
        "spice_level": 6,
        "allergens": [],
        "price": 0,
        "prep_minutes": -1,
        "rating": 4,
    }
    with pytest.raises(DatasetError) as caught:
        validate_dataset([restaurant, restaurant | {"id": "invalid"}], [dish, dish])
    fields = {(issue.row_id, issue.field) for issue in caught.value.issues}
    assert {
        ("R001", "rating"),
        ("R001", "price_band"),
        ("R001", "open_hours"),
        ("invalid", "id"),
        ("D0001", "restaurant_id"),
        ("D0001", "jain_friendly"),
        ("D0001", "spice_level"),
        ("D0001", "price"),
        ("D0001", "prep_minutes"),
        ("D0001", "id"),
    } <= fields
    assert any(issue.message == "Duplicate id" for issue in caught.value.issues)


def test_full_dataset_validates() -> None:
    data = load_dataset(DEFAULT_DATA_DIR)
    assert len(data.restaurants) == 120
    assert len(data.dishes) == 3000


def test_allergen_normalization_preserves_raw_labels() -> None:
    data = load_dataset(DEFAULT_DATA_DIR)
    fish_fry_count = 0
    for dish in data.dishes:
        row = build_dish_row(dish)
        assert row["allergens_raw"] == dish.allergens
        canonical = sorted(dish_allergens(dish.allergens, dish.name))
        assert row["allergens"] == canonical
        if "fish fry" in dish.name.casefold():
            fish_fry_count += 1
            assert "fish" in canonical
    assert fish_fry_count > 0


def test_description_is_preserved_and_flagged() -> None:
    data = load_dataset(DEFAULT_DATA_DIR)
    flagged = set()
    for restaurant in data.restaurants:
        row = build_restaurant_row(restaurant)
        assert row["description"] == restaurant.description
        if row["injection_flags"]:
            flagged.add(restaurant.id)
    assert flagged == FLAGGED


async def _snapshot(session: AsyncSession) -> tuple[list[tuple[object, ...]], ...]:
    return tuple(
        [
            [tuple(row) for row in await session.execute(select(table).order_by(table.c.id))]
            for table in (Restaurant.__table__, Dish.__table__, OpeningHours.__table__)
        ]
    )


@pytest.mark.db
async def test_seed_is_idempotent(db: async_sessionmaker[AsyncSession]) -> None:
    data = load_dataset(DEFAULT_DATA_DIR)
    async with db.begin() as session:
        await session.execute(text("TRUNCATE restaurants RESTART IDENTITY CASCADE"))
        first = await seed(session, data)
        before = await _snapshot(session)
        assert tuple(map(len, before)) == (120, 3000, first.opening_hours)
        assert first.opening_hours == sum(
            len(parse_open_hours(row.open_hours)) for row in data.restaurants
        )
        flagged = await session.execute(select(Restaurant.id, Restaurant.injection_flags))
        assert {restaurant_id for restaurant_id, flags in flagged if flags} == FLAGGED
        dish = await session.get(Dish, "D0001")
        assert dish is not None
        assert set(dish.allergens) <= CANONICAL
        assert dish.allergens == sorted(dish_allergens(dish.allergens_raw, dish.name))

    async with db.begin() as session:
        assert await seed(session, data) == first
        assert await _snapshot(session) == before
