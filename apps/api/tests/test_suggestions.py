import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import get_args

import httpx
import pytest

from twiggy_api.commerce.search import CITY_CENTROIDS
from twiggy_api.db.models import Diet, VegType
from twiggy_api.policy.kernel import DietaryProfile, DishFacts, decide
from twiggy_api.policy.ontology import dish_allergens
from twiggy_api.suggest import weather
from twiggy_api.suggest.router import Part, part_of_day, pick, ranked
from twiggy_api.suggest.weather import City, Current, Weather, weather_for

DATA = Path(__file__).resolve().parents[3] / "data" / "twiggy_genie_v1"
PLACES = json.loads((DATA / "restaurants.json").read_text(encoding="utf-8"))
MENUS: dict[City, list[tuple[DishFacts, float]]] = {c: [] for c in City}
_CITY = {r["id"]: City(r["city"]) for r in PLACES}
for _d in json.loads((DATA / "dishes.json").read_text(encoding="utf-8")):
    _codes = dish_allergens(_d["allergens"], _d["name"])
    _facts = DishFacts(_d["id"], _d["name"], VegType(_d["veg_type"]), _d["jain_friendly"], _codes)
    MENUS[_CITY[_d["restaurant_id"]]].append((_facts, _d["rating"]))


@pytest.mark.parametrize("diet", list(Diet))
@pytest.mark.parametrize("allergens", [[], ["shellfish"], ["dairy"], ["gluten", "peanut"]])
def test_every_chip_is_safe_and_on_the_city_menu(diet: Diet, allergens: list[str]) -> None:
    who = DietaryProfile.of(diet, allergens)
    for city, menu in MENUS.items():
        allowed = {d.name.split(" (")[0] for d, _ in menu if decide(who, d).allowed}
        for part in get_args(Part):
            for kind in (*get_args(Weather), None):
                chips = pick(ranked(city, part, kind), menu, who)
                assert len(set(chips)) == min(4, len(allowed))
                assert set(chips) <= allowed, (city, part, kind)


def test_no_prawns_for_the_shellfish_demo_seat() -> None:
    who = DietaryProfile.of(Diet.NONVEG, ["shellfish"])
    chips = pick(ranked(City.CHENNAI, "evening", "clear"), MENUS[City.CHENNAI], who)
    assert not {"Prawn Curry", "Crab Masala"} & set(chips)


@pytest.mark.parametrize(
    ("hour", "part"), [(0, "morning"), (6, "afternoon"), (11, "evening"), (17, "night")]
)
def test_ist(hour: int, part: Part) -> None:
    assert part_of_day(datetime(2026, 1, 1, hour, tzinfo=UTC)) == part


@pytest.mark.parametrize(
    ("temp", "rain", "showers", "expected"),
    [
        (32, 0, 0, "hot"),
        (20, 0, 0, "cool"),
        (25, 0, 0, "clear"),
        (35, 1, 0, "rain"),
        (18, 0, 1, "rain"),
    ],
)
def test_weather_kind(temp: int, rain: int, showers: int, expected: Weather) -> None:
    assert Current(temperature_2m=temp, rain=rain, showers=showers).kind() == expected


async def test_single_flight_and_expiry(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[City] = []
    clock = 0

    async def fetch(city: City) -> Weather:
        calls.append(city)
        await asyncio.sleep(0)
        if city == City.PUNE:
            raise httpx.ReadTimeout("offline")
        return "rain"

    monkeypatch.setattr(weather, "_fetch", fetch)
    monkeypatch.setattr(weather, "_cache", {})
    monkeypatch.setattr(weather, "monotonic", lambda: clock)
    for clock in (0, 299, 300, 1799, 1800):  # noqa: B007 (read by the lambda above)
        assert await asyncio.gather(*(weather_for(City.DELHI) for _ in range(3))) == ["rain"] * 3
        assert await weather_for(City.PUNE) is None
    assert calls == [City.DELHI, City.PUNE, City.PUNE, City.PUNE, City.DELHI]


async def test_weather_request_is_anonymous(monkeypatch: pytest.MonkeyPatch) -> None:
    requests: list[httpx.Request] = []

    async def respond(self: httpx.AsyncHTTPTransport, request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200, json={"current": {"temperature_2m": 26, "rain": 1, "showers": 0}}
        )

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", respond)
    monkeypatch.setattr(weather, "_cache", {})
    assert await weather_for(City.DELHI) == "rain"
    (request,) = requests
    assert "user-agent" not in request.headers
    lat, lon = CITY_CENTROIDS["delhi"]
    assert dict(request.url.params) == {
        "latitude": str(lat),
        "longitude": str(lon),
        "current": "temperature_2m,rain,showers",
    }


@pytest.mark.db
async def test_endpoint_uses_the_signed_in_persons_profile(
    client: httpx.AsyncClient, seeded: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(weather, "_cache", {c: (float("inf"), None) for c in City})
    assert (await client.get("/api/suggestions")).status_code == 401
    body = {"diet": "jain", "allergens": ["dairy"], "city": "Chennai"}
    token = (await client.post("/api/eval/token", json=body)).json()["token"]
    got = await client.get("/api/suggestions", headers={"Authorization": f"Bearer {token}"})
    who = DietaryProfile.of(Diet.JAIN, ["dairy"])
    allowed = {d.name.split(" (")[0] for d, _ in MENUS[City.CHENNAI] if decide(who, d).allowed}
    assert set(got.json()["chips"]) <= allowed
    assert got.json()["chips"]
