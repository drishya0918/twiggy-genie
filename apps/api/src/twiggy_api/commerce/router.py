"""Public restaurant and dish search routes."""

from typing import Annotated

from fastapi import APIRouter, Query

from twiggy_api.auth.deps import SessionDep
from twiggy_api.commerce.search import (
    DishQuery,
    DishResult,
    RestaurantPage,
    RestaurantQuery,
    search_dishes,
    search_restaurants,
)

router = APIRouter(prefix="/api", tags=["catalogue"])


@router.get("/restaurants")
async def restaurants(
    session: SessionDep, query: Annotated[RestaurantQuery, Query()]
) -> RestaurantPage:
    return await search_restaurants(session, query)


@router.get("/dishes/search")
async def dishes(session: SessionDep, query: Annotated[DishQuery, Query()]) -> list[DishResult]:
    return await search_dishes(session, query)
