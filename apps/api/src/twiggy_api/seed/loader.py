"""Validate the JSON catalogue before writing it in a caller-owned transaction."""

import json
import re
from collections import Counter, defaultdict
from datetime import time
from pathlib import Path
from typing import Annotated, cast

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import Table, delete, insert, or_, select
from sqlalchemy.dialects.postgresql import Insert
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy_api.commerce.hours import parse_open_hours
from twiggy_api.db.models import Dish, OpeningHours, Restaurant, VegType
from twiggy_api.policy.ontology import dish_allergens
from twiggy_api.policy.untrusted import screen

DEFAULT_DATA_DIR = Path("data/twiggy_genie_v1")
RestaurantId = Annotated[str, Field(pattern=r"^R\d{3}$")]
DishId = Annotated[str, Field(pattern=r"^D\d{4}$")]
Rating = Annotated[float, Field(ge=0, le=5)]


class CatalogueRow(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    id: str
    rating: Rating


class RestaurantRow(CatalogueRow):
    id: RestaurantId
    name: Annotated[str, Field(max_length=120)]
    city: Annotated[str, Field(max_length=64)]
    cuisine: Annotated[str, Field(max_length=64)]
    description: str
    lat: Annotated[float, Field(ge=-90, le=90)]
    lng: Annotated[float, Field(ge=-180, le=180)]
    price_band: Annotated[int, Field(ge=1, le=4)]
    open_hours: Annotated[str, Field(max_length=32)]
    is_open: bool


class DishRow(CatalogueRow):
    id: DishId
    restaurant_id: RestaurantId
    name: Annotated[str, Field(max_length=160)]
    veg_type: Annotated[str, Field(pattern=r"^(veg|egg|nonveg)$")]
    jain_friendly: bool
    spice_level: Annotated[int, Field(ge=0, le=5)]
    allergens: list[Annotated[str, Field(max_length=64)]]
    price: Annotated[int, Field(gt=0, le=2_147_483_647)]
    prep_minutes: Annotated[int, Field(gt=0, le=32_767)]


class DatasetIssue(BaseModel):
    source: str
    row_id: str
    field: str
    message: str


class DatasetError(ValueError):
    def __init__(self, issues: list[DatasetIssue]) -> None:
        self.issues = issues
        super().__init__(
            "\n".join(
                f"{issue.source} {issue.row_id} {issue.field}: {issue.message}" for issue in issues
            )
        )


class Dataset(BaseModel):
    restaurants: list[RestaurantRow]
    dishes: list[DishRow]


class SeedReport(BaseModel):
    restaurants: int
    dishes: int
    opening_hours: int


def _validate_rows[Row: CatalogueRow](
    rows: object, model: type[Row], source: str, issues: list[DatasetIssue]
) -> tuple[list[Row], set[str]]:
    if not isinstance(rows, list):
        issues.append(DatasetIssue(source=source, row_id="-", field="$", message="Expected a list"))
        return [], set()

    valid = []
    ids: set[str] = set()
    pattern = r"R\d{3}" if model is RestaurantRow else r"D\d{4}"
    for index, row in enumerate(rows, 1):
        candidate = row.get("id") if isinstance(row, dict) else None
        row_id = candidate if isinstance(candidate, str) else f"#{index}"
        if isinstance(candidate, str) and re.fullmatch(pattern, candidate):
            if candidate in ids:
                issues.append(
                    DatasetIssue(source=source, row_id=row_id, field="id", message="Duplicate id")
                )
            ids.add(candidate)
        try:
            valid.append(model.model_validate(row))
        except ValidationError as exc:
            issues.extend(
                DatasetIssue(
                    source=source,
                    row_id=row_id,
                    field=".".join(map(str, error["loc"])) or "$",
                    message=error["msg"],
                )
                for error in exc.errors()
            )
    return valid, ids


def validate_dataset(restaurants: object, dishes: object) -> Dataset:
    return _validate_dataset(restaurants, dishes, [])


def _validate_dataset(restaurants: object, dishes: object, issues: list[DatasetIssue]) -> Dataset:
    restaurant_rows, ids = _validate_rows(restaurants, RestaurantRow, "restaurants", issues)
    dish_rows, _ = _validate_rows(dishes, DishRow, "dishes", issues)
    # Check each rule whose input fields are usable, even if other fields in the row failed.
    if isinstance(restaurants, list):
        for index, row in enumerate(restaurants, 1):
            if isinstance(row, dict) and isinstance(raw_hours := row.get("open_hours"), str):
                try:
                    parse_open_hours(raw_hours)
                except ValueError as exc:
                    issues.append(
                        DatasetIssue(
                            source="restaurants",
                            row_id=str(row.get("id", f"#{index}")),
                            field="open_hours",
                            message=str(exc),
                        )
                    )
    if isinstance(dishes, list):
        for index, row in enumerate(dishes, 1):
            if not isinstance(row, dict):
                continue
            row_id = str(row.get("id", f"#{index}"))
            restaurant_id = row.get("restaurant_id")
            if (
                isinstance(restaurant_id, str)
                and re.fullmatch(r"R\d{3}", restaurant_id)
                and restaurant_id not in ids
            ):
                issues.append(
                    DatasetIssue(
                        source="dishes",
                        row_id=row_id,
                        field="restaurant_id",
                        message="Unknown restaurant id",
                    )
                )
            if row.get("jain_friendly") is True and row.get("veg_type") in ("egg", "nonveg"):
                issues.append(
                    DatasetIssue(
                        source="dishes",
                        row_id=row_id,
                        field="jain_friendly",
                        message="Jain-friendly dishes must be vegetarian",
                    )
                )
    for dish in dish_rows:
        try:
            dish_allergens(dish.allergens, dish.name)
        except ValueError as exc:
            issues.append(
                DatasetIssue(
                    source="dishes",
                    row_id=dish.id,
                    field="allergens",
                    message=str(exc),
                )
            )
    if issues:
        raise DatasetError(issues)
    return Dataset(restaurants=restaurant_rows, dishes=dish_rows)


def load_dataset(dir: Path) -> Dataset:
    issues: list[DatasetIssue] = []

    def read(source: str) -> object:
        try:
            return json.loads((dir / f"{source}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            issues.append(DatasetIssue(source=source, row_id="-", field="$", message=str(exc)))
            return []

    return _validate_dataset(read("restaurants"), read("dishes"), issues)


def build_dish_row(row: DishRow) -> dict[str, object]:
    return {
        **row.model_dump(exclude={"allergens", "price", "veg_type"}),
        "veg_type": VegType(row.veg_type),
        "price_inr": row.price,
        "allergens_raw": row.allergens,
        "allergens": sorted(dish_allergens(row.allergens, row.name)),
    }


def build_restaurant_row(row: RestaurantRow) -> dict[str, object]:
    return {
        **row.model_dump(exclude={"open_hours"}),
        "open_hours_raw": row.open_hours,
        "injection_flags": list(screen(row.description).flags),
    }


def _upsert(table: Table) -> Insert:
    statement = pg_insert(table)
    columns = [column for column in table.columns if column.name != "id"]
    return statement.on_conflict_do_update(
        index_elements=["id"],
        set_={column.name: statement.excluded[column.name] for column in columns},
        where=or_(
            *(column.is_distinct_from(statement.excluded[column.name]) for column in columns)
        ),
    )


async def seed(session: AsyncSession, data: Dataset) -> SeedReport:
    """Upsert the catalogue and replace changed hour schedules; caller commits."""
    # A stable lock order lets overlapping imports serialize through restaurant upserts.
    restaurants = sorted(data.restaurants, key=lambda row: row.id)
    dishes = sorted(data.dishes, key=lambda row: row.id)
    hours_count = 0
    if restaurants:
        await session.execute(
            _upsert(cast(Table, Restaurant.__table__)),
            [build_restaurant_row(row) for row in restaurants],
        )
        existing = await session.scalars(
            select(OpeningHours).where(
                OpeningHours.restaurant_id.in_([row.id for row in restaurants])
            )
        )
        schedules: dict[str, Counter[tuple[int | None, time, time]]] = defaultdict(Counter)
        for hour in existing:
            schedules[hour.restaurant_id][hour.weekday, hour.opens_at, hour.closes_at] += 1
        replaced_ids: list[str] = []
        replacement_hours: list[dict[str, object]] = []
        for row in restaurants:
            windows = parse_open_hours(row.open_hours)
            hours_count += len(windows)
            desired = Counter((w.weekday, w.opens_at, w.closes_at) for w in windows)
            if desired == schedules[row.id]:
                continue
            replaced_ids.append(row.id)
            replacement_hours.extend(
                {
                    "restaurant_id": row.id,
                    "weekday": window.weekday,
                    "opens_at": window.opens_at,
                    "closes_at": window.closes_at,
                }
                for window in windows
            )

        if replaced_ids:
            await session.execute(
                delete(OpeningHours).where(OpeningHours.restaurant_id.in_(replaced_ids))
            )
            await session.execute(insert(OpeningHours), replacement_hours)

    if dishes:
        await session.execute(
            _upsert(cast(Table, Dish.__table__)), [build_dish_row(row) for row in dishes]
        )
    return SeedReport(restaurants=len(restaurants), dishes=len(dishes), opening_hours=hours_count)
