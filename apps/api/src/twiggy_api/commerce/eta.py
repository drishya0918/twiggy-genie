"""Estimate delivery times from preparation, kitchen load, and travel."""

from math import ceil, isfinite

from pydantic import BaseModel, ConfigDict

from twiggy_api.commerce.geo import ROAD_FACTOR, haversine_km, rider_speed_kmph


class EtaBreakdown(BaseModel):
    model_config = ConfigDict(frozen=True)

    prep: float
    kitchen_queue: float
    travel: float
    handoff: float


class EtaEstimate(BaseModel):
    model_config = ConfigDict(frozen=True)

    p50_minutes: int
    p90_minutes: int
    breakdown: EtaBreakdown


def estimate_eta(
    *,
    prep_minutes: int,
    distance_km: float,
    city: str,
    hour_ist: int,
    kitchen_load: int = 0,
) -> EtaEstimate:
    """Estimate ETA using the cart's longest prep time and straight-line distance."""
    if prep_minutes < 1:
        raise ValueError("prep_minutes must be at least 1")
    if not isfinite(distance_km) or distance_km < 0:
        raise ValueError("distance_km must be finite and non-negative")
    if kitchen_load < 0:
        raise ValueError("kitchen_load must be non-negative")

    kitchen_queue = 2.0 * min(kitchen_load, 10)
    travel = distance_km * ROAD_FACTOR / rider_speed_kmph(city, hour_ist) * 60
    handoff = 4.0
    p50 = ceil(prep_minutes + kitchen_queue + travel + handoff)
    p90 = ceil(p50 + 0.25 * prep_minutes + 0.35 * travel + 0.5 * kitchen_queue + 3)
    return EtaEstimate(
        p50_minutes=p50,
        p90_minutes=p90,
        breakdown=EtaBreakdown(
            prep=float(prep_minutes),
            kitchen_queue=kitchen_queue,
            travel=travel,
            handoff=handoff,
        ),
    )


def estimate_for_points(
    *,
    prep_minutes: int,
    from_lat: float,
    from_lng: float,
    to_lat: float,
    to_lng: float,
    city: str,
    hour_ist: int,
    kitchen_load: int = 0,
) -> EtaEstimate:
    """Estimate ETA between coordinates in degrees."""
    return estimate_eta(
        prep_minutes=prep_minutes,
        distance_km=haversine_km(from_lat, from_lng, to_lat, to_lng),
        city=city,
        hour_ist=hour_ist,
        kitchen_load=kitchen_load,
    )
