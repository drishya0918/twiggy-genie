"""Offline approximations for delivery addresses in supported cities."""

from __future__ import annotations

from hashlib import sha256

from twiggy_api.commerce.search import CITY_CENTROIDS
from twiggy_api.errors import ApiError


def geocode(city: str, line: str) -> tuple[float, float]:
    centroid = CITY_CENTROIDS.get(city.strip().casefold())
    if centroid is None:
        cities = ", ".join(name.title() for name in sorted(CITY_CENTROIDS))
        raise ApiError(
            422,
            "UNKNOWN_CITY",
            "No offline geocoding is available for this city.",
            hint=f"Supply coordinates or use a supported city: {cities}.",
        )

    digest = sha256(line.strip().encode("utf-8")).digest()
    # Each axis moves at most 0.018 degrees, keeping the diagonal under 3 km.
    lat_offset = (int.from_bytes(digest[:4]) / (2**32 - 1) - 0.5) * 0.036
    lng_offset = (int.from_bytes(digest[4:8]) / (2**32 - 1) - 0.5) * 0.036
    return centroid[0] + lat_offset, centroid[1] + lng_offset
