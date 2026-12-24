"""Anonymous city-centre weather, shared by requests in one worker."""

import asyncio
from enum import StrEnum
from time import monotonic
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field

from twiggy_api.commerce.search import CITY_CENTROIDS


class City(StrEnum):
    BENGALURU = "Bengaluru"
    CHENNAI = "Chennai"
    DELHI = "Delhi"
    HYDERABAD = "Hyderabad"
    MUMBAI = "Mumbai"
    PUNE = "Pune"


Weather = Literal["hot", "rain", "cool", "clear"]


class Current(BaseModel):
    model_config = ConfigDict(strict=True, allow_inf_nan=False)

    temperature_2m: float
    rain: float = Field(ge=0)
    showers: float = Field(ge=0)

    def kind(self) -> Weather:
        if self.rain or self.showers:
            return "rain"
        if self.temperature_2m >= 32:
            return "hot"
        if self.temperature_2m <= 20:
            return "cool"
        return "clear"


class Forecast(BaseModel):
    current: Current


async def _fetch(city: City) -> Weather:
    lat, lon = CITY_CENTROIDS[city.casefold()]
    async with httpx.AsyncClient(timeout=2, trust_env=False) as client:
        del client.headers["user-agent"]
        response = await client.get(
            "https://api.open-meteo.com/v1/forecast",
            params={"latitude": lat, "longitude": lon, "current": "temperature_2m,rain,showers"},
        )
        response.raise_for_status()
        return Forecast.model_validate_json(response.content).current.kind()


_locks = {city: asyncio.Lock() for city in City}
_cache: dict[City, tuple[float, Weather | None]] = {}


async def weather_for(city: City) -> Weather | None:
    async with _locks[city]:
        cached = _cache.get(city)
        if cached and monotonic() < cached[0]:
            return cached[1]

        kind: Weather | None
        try:
            async with asyncio.timeout(2):
                kind = await _fetch(city)
        except Exception:
            # Weather is optional. Back off even for malformed provider responses.
            kind = None
        _cache[city] = (monotonic() + (300 if kind is None else 1800), kind)
        return kind
