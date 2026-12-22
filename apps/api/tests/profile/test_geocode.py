from twiggy_api.commerce.search import CITY_CENTROIDS
from twiggy_api.profile.geocode import geocode


def test_geocode_is_stable_and_near_centroid() -> None:
    point = geocode("Bengaluru", "42 Church Street")
    assert point == geocode(" bengaluru ", "42 Church Street")
    assert point != geocode("Bengaluru", "13 Brigade Road")

    lat, lng = CITY_CENTROIDS["bengaluru"]
    assert abs(point[0] - lat) <= 0.018
    assert abs(point[1] - lng) <= 0.018
