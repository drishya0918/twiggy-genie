import pytest
from hypothesis import given
from hypothesis import strategies as st

from twiggy_api.commerce.eta import estimate_eta, estimate_for_points
from twiggy_api.commerce.geo import haversine_km


def test_worked_eta() -> None:
    eta = estimate_eta(prep_minutes=20, distance_km=4, city="Chennai", hour_ist=12, kitchen_load=3)

    # Travel is 4 * 1.35 / 20 * 60 = 16.2 minutes.
    assert eta.breakdown.model_dump() == pytest.approx(
        {"prep": 20.0, "kitchen_queue": 6.0, "travel": 16.2, "handoff": 4.0}
    )
    assert eta.p50_minutes == 47  # ceil(20 + 6 + 16.2 + 4)
    assert eta.p90_minutes == 64  # ceil(47 + 5 + 5.67 + 3 + 3)


def test_estimate_for_points() -> None:
    start = (12.9756, 77.6066)
    end = (12.9352, 77.6245)
    assert estimate_for_points(
        prep_minutes=20,
        from_lat=start[0],
        from_lng=start[1],
        to_lat=end[0],
        to_lng=end[1],
        city="Bengaluru",
        hour_ist=12,
        kitchen_load=2,
    ) == estimate_eta(
        prep_minutes=20,
        distance_km=haversine_km(*start, *end),
        city="Bengaluru",
        hour_ist=12,
        kitchen_load=2,
    )


@given(
    prep=st.integers(1, 240),
    distance=st.floats(0, 100),
    load=st.integers(0, 30),
    minutes_added=st.integers(1, 240),
    distance_added=st.floats(0, 100),
    orders_added=st.integers(1, 30),
)
def test_eta_monotonicity(
    prep: int,
    distance: float,
    load: int,
    minutes_added: int,
    distance_added: float,
    orders_added: int,
) -> None:
    base = estimate_eta(
        prep_minutes=prep, distance_km=distance, city="Pune", hour_ist=12, kitchen_load=load
    )
    assert base.p90_minutes >= base.p50_minutes >= 1

    for next_prep, next_distance, next_load, hour in (
        (prep + minutes_added, distance, load, 12),
        (prep, distance + distance_added, load, 12),
        (prep, distance, load + orders_added, 12),
        (prep, distance, load, 19),
    ):
        eta = estimate_eta(
            prep_minutes=next_prep,
            distance_km=next_distance,
            city="Pune",
            hour_ist=hour,
            kitchen_load=next_load,
        )
        assert eta.p50_minutes >= base.p50_minutes
        assert eta.p90_minutes >= base.p90_minutes


def test_queue_cap() -> None:
    eta = estimate_eta(prep_minutes=1, distance_km=0, city="Delhi", hour_ist=12, kitchen_load=15)
    assert eta.breakdown.kitchen_queue == 20


@pytest.mark.parametrize(
    ("prep", "distance", "load", "hour", "invalid_field"),
    [
        (0, 1.0, 0, 12, "prep_minutes"),
        (1, -1.0, 0, 12, "distance_km"),
        (1, float("nan"), 0, 12, "distance_km"),
        (1, float("inf"), 0, 12, "distance_km"),
        (1, 1.0, -1, 12, "kitchen_load"),
        (1, 1.0, 0, 24, "hour_ist"),
    ],
)
def test_invalid_eta(prep: int, distance: float, load: int, hour: int, invalid_field: str) -> None:
    with pytest.raises(ValueError, match=invalid_field):
        estimate_eta(
            prep_minutes=prep, distance_km=distance, city="Delhi", hour_ist=hour, kitchen_load=load
        )
