import pytest
from hypothesis import given
from hypothesis import strategies as st

from twiggy_api.commerce.geo import haversine_km, rider_speed_kmph, road_km

points = st.tuples(st.floats(-90, 90), st.floats(-180, 180))


def test_bengaluru_distance() -> None:
    coordinates = (12.9756, 77.6066, 12.9352, 77.6245)
    assert haversine_km(*coordinates) == pytest.approx(4.9, abs=0.3)
    assert road_km(*coordinates) == pytest.approx(haversine_km(*coordinates) * 1.35)


def test_zero_distance() -> None:
    assert haversine_km(12.9756, 77.6066, 12.9756, 77.6066) == 0


def test_symmetric_distance() -> None:
    assert haversine_km(0, 0, 0, 1) == haversine_km(0, 1, 0, 0)


@given(a=points, b=points, c=points)
def test_distance_properties(
    a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]
) -> None:
    distance = haversine_km(*a, *b)
    assert distance >= 0
    assert distance == pytest.approx(haversine_km(*b, *a), abs=1e-6, rel=0)
    assert distance <= haversine_km(*a, *c) + haversine_km(*c, *b) + 1e-6


@pytest.mark.parametrize("city", ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"])
def test_rider_speed_hours(city: str) -> None:
    base_speed = rider_speed_kmph(city, 12)
    assert 16 <= base_speed <= 24
    for hour in (8, 9, 18, 19, 20):
        assert rider_speed_kmph(city, hour) < base_speed
    for hour in (7, 10, 17, 21, 22, 5):
        assert rider_speed_kmph(city, hour) == base_speed
    for hour in (23, 0, 4):
        assert rider_speed_kmph(city, hour) > base_speed


def test_city_lookup_and_default() -> None:
    assert rider_speed_kmph("  BeNGaLuRu ", 12) == rider_speed_kmph("Bengaluru", 12)
    assert rider_speed_kmph("Unknown", 12) == 20
    assert rider_speed_kmph("Unknown", 8) == pytest.approx(14)


@pytest.mark.parametrize("hour", [-1, 24])
def test_invalid_hour(hour: int) -> None:
    with pytest.raises(ValueError, match="hour_ist"):
        rider_speed_kmph("Pune", hour)
