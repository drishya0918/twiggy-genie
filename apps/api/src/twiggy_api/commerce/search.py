"""Public catalogue queries, ranking and pagination."""

from base64 import b64decode, urlsafe_b64encode
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from math import ceil
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import (
    ColumnElement,
    Subquery,
    and_,
    case,
    func,
    literal_column,
    or_,
    select,
    true,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer, selectinload

from twiggy_api.commerce.eta import EtaEstimate, estimate_eta
from twiggy_api.commerce.geo import haversine_km
from twiggy_api.commerce.hours import IST, OpenStatus, Window, restaurant_status
from twiggy_api.db.models import Dish, Restaurant, VegType
from twiggy_api.errors import ApiError

# Representative central points for the six dataset cities (latitude, longitude).
CITY_CENTROIDS = {
    "bengaluru": (12.9716, 77.5946),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "pune": (18.5204, 73.8567),
}


class RestaurantQuery(BaseModel):
    city: str = Field(default="", max_length=64)
    q: str = Field(default="", max_length=160)
    cuisine: str = Field(default="", max_length=64)
    veg_only: bool = False
    max_price_inr: int | None = Field(default=None, gt=0, le=2_147_483_647)
    max_price_band: int | None = Field(default=None, ge=1, le=4)
    min_rating: float | None = Field(default=None, ge=0, le=5)
    max_eta_minutes: int | None = Field(default=None, gt=0)
    open_now: bool = False
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    sort: Literal["relevance", "rating", "eta", "price"] = "relevance"
    limit: int = Field(default=20, ge=1, le=50)
    cursor: str | None = Field(default=None, max_length=512)


class RestaurantResult(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    price_band: int
    distance_km: float
    eta: EtaEstimate = Field(description="Typical: uses the restaurant's median prep time.")
    fastest_eta: EtaEstimate | None = Field(
        default=None, description="For the quickest dish that matches the veg and price filters."
    )
    open_status: OpenStatus
    veg_dish_count: int
    min_dish_price_inr: int | None
    flags: list[str]


class RestaurantPage(BaseModel):
    items: list[RestaurantResult]
    next_cursor: str | None


class Cursor(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    offset: int = Field(ge=0)
    query_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


def _query_hash(query: RestaurantQuery) -> str:
    return sha256(query.model_dump_json(exclude={"cursor"}).encode()).hexdigest()


def decode_cursor(query: RestaurantQuery) -> int:
    if not query.cursor:
        return 0
    try:
        token = query.cursor
        raw = b64decode(token + "=" * (-len(token) % 4), altchars=b"-_", validate=True)
        cursor = Cursor.model_validate_json(raw)
    except ValueError as exc:
        raise ApiError(400, "INVALID_CURSOR", "Use a cursor from the restaurant response.") from exc
    if cursor.query_hash != _query_hash(query):
        raise ApiError(
            400, "CURSOR_MISMATCH", "The cursor belongs to a different restaurant query."
        )
    return cursor.offset


def paginate(
    ranked: Sequence[RestaurantResult], query: RestaurantQuery, offset: int
) -> RestaurantPage:
    end = offset + query.limit
    next_cursor = None
    if end < len(ranked):
        token = Cursor(offset=end, query_hash=_query_hash(query)).model_dump_json()
        next_cursor = urlsafe_b64encode(token.encode()).decode().rstrip("=")
    return RestaurantPage(items=list(ranked[offset:end]), next_cursor=next_cursor)


def _relevance(result: RestaurantResult, q: str) -> int:
    name = result.name.casefold()
    if not q:
        return 1
    if name == q:
        return 0
    if name.startswith(q):
        return 1
    if q in name:
        return 2
    if q in result.cuisine.casefold():
        return 3
    return 4


def _best_p50(result: RestaurantResult) -> int:
    return (result.fastest_eta or result.eta).p50_minutes


def filter_and_rank(
    results: Sequence[RestaurantResult], query: RestaurantQuery
) -> list[RestaurantResult]:
    q = query.q.strip().casefold()
    filtered = [
        result
        for result in results
        if (not q or _relevance(result, q) < 4)
        and (not query.veg_only or result.veg_dish_count > 0)
        and (query.max_price_band is None or result.price_band <= query.max_price_band)
        and (
            query.max_price_inr is None
            or (
                result.min_dish_price_inr is not None
                and result.min_dish_price_inr <= query.max_price_inr
            )
        )
        and (query.max_eta_minutes is None or _best_p50(result) <= query.max_eta_minutes)
        and (not query.open_now or result.open_status.is_open)
    ]

    def rank(result: RestaurantResult) -> tuple[float, float, str]:
        primary: float
        match query.sort:
            case "rating":
                primary = -result.rating
            case "eta":
                primary = _best_p50(result)
            case "price":
                primary = (
                    result.min_dish_price_inr
                    if result.min_dish_price_inr is not None
                    else float("inf")
                )
            case _:
                primary = _relevance(result, q)
        return primary, -result.rating, result.id

    return sorted(filtered, key=rank)


@dataclass(frozen=True)
class MenuStats:
    """What a restaurant card needs to know about its menu, counted by Postgres."""

    median_prep: float | None
    fastest_prep: int | None  # among dishes that match the veg and price filters
    veg_count: int
    min_price_inr: int | None


def _menu_stats(query: RestaurantQuery) -> Subquery:
    matching: list[ColumnElement[bool]] = [true()]
    if query.veg_only:
        matching.append(Dish.veg_type == VegType.VEG)
    if query.max_price_inr is not None:
        matching.append(Dish.price_inr <= query.max_price_inr)
    return (
        select(
            Dish.restaurant_id,
            func.percentile_cont(0.5).within_group(Dish.prep_minutes).label("median_prep"),
            func.min(Dish.prep_minutes).filter(and_(*matching)).label("fastest_prep"),
            func.count().filter(Dish.veg_type == VegType.VEG).label("veg_count"),
            func.min(Dish.price_inr).label("min_price_inr"),
        )
        .group_by(Dish.restaurant_id)
        .subquery()
    )


def restaurant_result(
    restaurant: Restaurant,
    stats: MenuStats,
    query: RestaurantQuery,
    when: datetime,
    *,
    ignore_hours: bool = False,
) -> RestaurantResult:
    coordinates = (restaurant.lat, restaurant.lng)
    if query.lat is not None and query.lng is not None:
        origin = (query.lat, query.lng)
    else:
        # Unknown cities have zero estimated travel when no origin is provided.
        origin = CITY_CENTROIDS.get(restaurant.city.casefold(), coordinates)
    distance = haversine_km(*origin, *coordinates)
    prep = ceil(stats.median_prep) if stats.median_prep is not None else 1

    def eta(prep_minutes: int) -> EtaEstimate:
        return estimate_eta(
            prep_minutes=prep_minutes,
            distance_km=distance,
            city=restaurant.city,
            hour_ist=when.astimezone(IST).hour,
        )

    return RestaurantResult(
        id=restaurant.id,
        name=restaurant.name,
        city=restaurant.city,
        cuisine=restaurant.cuisine,
        rating=restaurant.rating,
        price_band=restaurant.price_band,
        distance_km=distance,
        eta=eta(prep),
        fastest_eta=eta(stats.fastest_prep) if stats.fastest_prep is not None else None,
        open_status=restaurant_status(
            operator_open=restaurant.is_open,
            windows=[
                Window(hour.opens_at, hour.closes_at, hour.weekday) for hour in restaurant.hours
            ],
            when=when,
            ignore_hours=ignore_hours,
        ),
        veg_dish_count=stats.veg_count,
        min_dish_price_inr=stats.min_price_inr,
        flags=restaurant.injection_flags,
    )


async def search_restaurants(
    session: AsyncSession, query: RestaurantQuery, *, ignore_hours: bool = False
) -> RestaurantPage:
    """`ignore_hours` is a server-side argument, never part of the public query."""
    offset = decode_cursor(query)
    if (query.lat is None) != (query.lng is None):
        raise ApiError(400, "INVALID_COORDINATES", "Supply both lat and lng.")
    menu = _menu_stats(query)
    stmt = (
        select(
            Restaurant,
            menu.c.median_prep,
            menu.c.fastest_prep,
            func.coalesce(menu.c.veg_count, 0),
            menu.c.min_price_inr,
        )
        .outerjoin(menu, menu.c.restaurant_id == Restaurant.id)
        .options(
            defer(Restaurant.description, raiseload=True),
            selectinload(Restaurant.hours),
        )
    )
    if query.city.strip():
        stmt = stmt.where(func.lower(Restaurant.city) == query.city.strip().lower())
    if query.cuisine.strip():
        stmt = stmt.where(func.lower(Restaurant.cuisine) == query.cuisine.strip().lower())
    if query.min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= query.min_rating)
    when = datetime.now(IST)
    rows = await session.execute(stmt)
    results = [
        restaurant_result(restaurant, MenuStats(*counts), query, when, ignore_hours=ignore_hours)
        for restaurant, *counts in rows
    ]
    return paginate(filter_and_rank(results, query), query, offset)


class DishQuery(BaseModel):
    q: str = Field(default="", max_length=160)
    city: str = Field(default="", max_length=64)
    veg_type: VegType | None = None
    max_price_inr: int | None = Field(default=None, gt=0, le=2_147_483_647)
    max_spice: int | None = Field(default=None, ge=1, le=5)
    restaurant_id: str | None = Field(default=None, pattern=r"^R\d{3}$")
    limit: int = Field(default=20, ge=1, le=50)


class DishResult(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    restaurant_id: str
    restaurant_name: str
    veg_type: VegType
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price_inr: int
    prep_minutes: int
    rating: float
    match_score: float


async def search_dishes(session: AsyncSession, query: DishQuery) -> list[DishResult]:
    q = query.q.strip()
    stmt = select(Dish, Restaurant.name).join(Restaurant)
    score: ColumnElement[float]
    if q:
        pattern = q.replace("!", "!!").replace("%", "!%").replace("_", "!_")
        substring = Dish.name.ilike(f"%{pattern}%", escape="!")
        simple: ColumnElement[Any] = literal_column("'simple'::regconfig")
        full_text = func.to_tsvector(simple, Dish.name).bool_op("@@")(
            func.plainto_tsquery(simple, q)
        )
        similarity = func.greatest(
            func.similarity(Dish.name, q), func.word_similarity(q, Dish.name)
        )
        score = func.greatest(similarity, case((or_(substring, full_text), 1.0), else_=0.0))
        scored = stmt.add_columns(score).where(
            or_(substring, full_text, Dish.name.bool_op("%")(q), similarity >= 0.45)
        )
    else:
        score = literal_column("0.0")
        scored = stmt.add_columns(score)

    if query.city.strip():
        scored = scored.where(func.lower(Restaurant.city) == query.city.strip().lower())
    if query.veg_type is not None:
        scored = scored.where(Dish.veg_type == query.veg_type)
    if query.max_price_inr is not None:
        scored = scored.where(Dish.price_inr <= query.max_price_inr)
    if query.max_spice is not None:
        scored = scored.where(Dish.spice_level <= query.max_spice)
    if query.restaurant_id:
        scored = scored.where(Dish.restaurant_id == query.restaurant_id)

    rows = await session.execute(
        scored.order_by(score.desc(), Dish.rating.desc(), Dish.id).limit(query.limit)
    )
    return [
        DishResult(
            id=dish.id,
            name=dish.name,
            restaurant_id=dish.restaurant_id,
            restaurant_name=restaurant_name,
            veg_type=dish.veg_type,
            jain_friendly=dish.jain_friendly,
            spice_level=dish.spice_level,
            allergens=dish.allergens,
            price_inr=dish.price_inr,
            prep_minutes=dish.prep_minutes,
            rating=dish.rating,
            match_score=match_score,
        )
        for dish, restaurant_name, match_score in rows
    ]
