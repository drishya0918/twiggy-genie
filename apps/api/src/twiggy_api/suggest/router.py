"""Time and weather suggestions drawn from the six city menus."""

from collections.abc import Iterable
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select

from twiggy_api.auth.deps import CurrentUser, SessionDep
from twiggy_api.commerce.hours import IST
from twiggy_api.commerce.menu import dietary_profile, dish_facts
from twiggy_api.db.models import Dish, Profile, Restaurant
from twiggy_api.policy.kernel import DietaryProfile, DishFacts, decide
from twiggy_api.suggest.weather import City, Weather, weather_for

router = APIRouter(prefix="/api/suggestions", tags=["suggestions"])
Part = Literal["morning", "afternoon", "evening", "night"]


class Suggestions(BaseModel):
    part_of_day: Part
    weather: Weather | None
    headline: str
    chips: list[str]


def now() -> datetime:
    return datetime.now(IST)


def part_of_day(at: datetime) -> Part:
    hour = at.astimezone(IST).hour
    if 5 <= hour < 11:
        return "morning"
    if 11 <= hour < 16:
        return "afternoon"
    if 16 <= hour < 22:
        return "evening"
    return "night"


# Each row lists dishes shared by Bengaluru/Delhi/Pune, then Chennai/Hyderabad/Mumbai.
Row = tuple[str, tuple[str, str], tuple[str, str]]
_MEALS: dict[Part, Row] = {
    "morning": ("Breakfast", ("Aloo Paratha", "Chole Bhature"), ("Idli Sambar", "Masala Dosa")),
    "afternoon": ("Lunch", ("Kadai Paneer", "Jeera Rice"), ("Lemon Rice", "Veg Dum Biryani")),
    "evening": ("Dinner", ("Dal Makhani", "Butter Chicken"), ("Paneer Biryani", "Prawn Curry")),
    "night": ("Late bites", ("Dabeli", "Chicken Kathi Roll"), ("Rava Upma", "Egg Biryani")),
}
_EXTRAS: dict[Weather | None, Row] = {
    "hot": ("to beat the heat", ("Fruit Custard", "Rasmalai"), ("Quinoa Salad", "Sprouts Chaat")),
    "rain": ("in the rain", ("Vada Pav", "Pav Bhaji"), ("Medu Vada", "Millet Khichdi")),
    "cool": ("for cool weather", ("Chilli Paneer", "Gulab Jamun"), ("Fish Fry", "Mutton Biryani")),
    "clear": ("in clear skies", ("Bhel Puri", "Pani Puri"), ("Paneer Tikka Salad", "Crab Masala")),
    None: ("ideas", ("Veg Hakka Noodles", "Chocolate Brownie"), ("Medu Vada", "Fish Fry")),
}


def ranked(city: City, part: Part, weather: Weather | None) -> list[str]:
    """Dish names for this moment, best first, then everything else we have an opinion on."""
    local = 1 if city in (City.BENGALURU, City.DELHI, City.PUNE) else 2
    first = [*_MEALS[part][local], *_EXTRAS[weather][local]]
    rest = [name for row in (*_MEALS.values(), *_EXTRAS.values()) for name in row[local]]
    return list(dict.fromkeys(first + rest))


def pick(
    names: list[str], menu: Iterable[tuple[DishFacts, float]], who: DietaryProfile
) -> list[str]:
    """Four dishes this person can really have. The same kernel that guards the cart decides,
    so someone allergic to shellfish is never offered prawn curry, even as an idea."""
    safe: dict[str, float] = {}
    for dish, rating in menu:
        if decide(who, dish).allowed:
            name = dish.name.split(" (")[0]
            safe[name] = max(rating, safe.get(name, 0.0))
    chips = [name for name in names if name in safe]
    chips += sorted(safe.keys() - set(chips), key=lambda n: (-safe[n], n))
    return chips[:4]


@router.get("")
async def suggestions(
    user: CurrentUser, session: SessionDep, at: Annotated[datetime, Depends(now)]
) -> Suggestions:
    profile = await session.get(Profile, user.id)
    part = part_of_day(at)
    try:
        city = City((profile.city if profile and profile.city else "").strip().title())
    except ValueError:  # no city yet, or one we don't serve: the page keeps its own ideas
        return Suggestions(part_of_day=part, weather=None, headline="", chips=[])
    rows = await session.scalars(
        select(Dish).join(Restaurant).where(Restaurant.city == city, Restaurant.is_open)
    )
    menu = [(dish_facts(d), float(d.rating)) for d in rows]
    who = await dietary_profile(session, user)
    weather = await weather_for(city)
    return Suggestions(
        part_of_day=part,
        weather=weather,
        headline=f"{_MEALS[part][0]} {_EXTRAS[weather][0]}",
        chips=pick(ranked(city, part, weather), menu, who),
    )
