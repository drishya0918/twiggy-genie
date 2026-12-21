"""Distance and rider speed estimates."""

from collections.abc import Mapping
from math import asin, cos, radians, sin, sqrt
from types import MappingProxyType
from typing import Final

EARTH_RADIUS_KM: Final = 6371.0088
ROAD_FACTOR: Final = 1.35
RIDER_BASE_SPEEDS: Final[Mapping[str, float]] = MappingProxyType(
    {
        "bengaluru": 18.0,
        "mumbai": 17.0,
        "delhi": 22.0,
        "hyderabad": 21.0,
        "chennai": 20.0,
        "pune": 19.0,
    }
)
DEFAULT_RIDER_SPEED_KMPH: Final = 20.0
PEAK_MULTIPLIER: Final = 0.7
LATE_NIGHT_MULTIPLIER: Final = 1.15


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Return the great-circle distance between two points in degrees."""
    latitude1, latitude2 = radians(lat1), radians(lat2)
    delta_latitude = radians(lat2 - lat1)
    delta_longitude = radians(lng2 - lng1)
    latitude_cosines = cos(latitude1) * cos(latitude2)
    haversine = sin(delta_latitude / 2) ** 2 + latitude_cosines * sin(delta_longitude / 2) ** 2
    if haversine > 0.5:
        # Measuring from the antipode avoids losing precision near half a revolution.
        antipodal_haversine = (
            sin(radians(lat1 + lat2) / 2) ** 2
            + latitude_cosines * sin(radians(180 - abs(lng2 - lng1)) / 2) ** 2
        )
        return EARTH_RADIUS_KM * (radians(180) - 2 * asin(sqrt(antipodal_haversine)))
    return 2 * EARTH_RADIUS_KM * asin(sqrt(haversine))


def road_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Estimate road distance from the straight-line distance."""
    return ROAD_FACTOR * haversine_km(lat1, lng1, lat2, lng2)


def rider_speed_kmph(city: str, hour_ist: int) -> float:
    """Estimate rider speed in IST, using a 20 km/h base for unknown cities."""
    if not 0 <= hour_ist <= 23:
        raise ValueError("hour_ist must be between 0 and 23")

    speed = RIDER_BASE_SPEEDS.get(city.strip().casefold(), DEFAULT_RIDER_SPEED_KMPH)
    if 8 <= hour_ist < 10 or 18 <= hour_ist < 21:
        return speed * PEAK_MULTIPLIER
    if hour_ist >= 23 or hour_ist < 5:
        return speed * LATE_NIGHT_MULTIPLIER
    return speed
