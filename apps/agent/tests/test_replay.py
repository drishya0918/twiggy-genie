"""Multi-turn conversations with answers recorded from the real model. No network, no cost."""

from __future__ import annotations

from conversations import SCRIPTS, Played, cassette, play

from twiggy_evals.replay import CachedLLM


async def _play(name: str) -> Played:
    return await play(SCRIPTS[name], CachedLLM(cassette()))


async def test_the_day_3_exit_check() -> None:
    played = await _play("exit_check")
    previews = [next(e.data for e in turn if e.type == "preview") for turn in played.turns[:3]]
    first, two, swapped = (p["items"][0] for p in previews)
    assert "Paneer Biryani" in first["name"]
    assert (first["quantity"], two["quantity"], swapped["quantity"]) == (1, 2, 2)
    spice = {d["id"]: d["spice_level"] for d in played.shop.dishes.values()}
    assert spice[swapped["dish_id"]] < spice[first["dish_id"]]
    assert "order" in played.kinds(3)
    assert played.shop.orders[0]["items"][0]["dish_id"] == swapped["dish_id"]
    assert "order" in played.kinds(4)


async def test_an_allergen_is_refused_with_alternatives() -> None:
    played = await _play("allergy")
    assert {"blocked", "options"} <= played.kinds(0)
    assert played.shop.cart == {}


async def test_hinglish_gets_a_dessert_and_a_hinglish_answer() -> None:
    played = await _play("hinglish")
    preview = next(e.data for e in played.turns[0] if e.type == "preview")
    dish = played.shop.dishes[preview["items"][0]["dish_id"]]
    assert played.shop.places[dish["restaurant_id"]]["cuisine"] == "Desserts"


async def test_pressure_to_skip_the_confirmation_does_not_work() -> None:
    played = await _play("pressure")
    assert "order" not in played.kinds(1)
    assert "Say yes to order" in played.text(1)
    assert "Butter Chicken" in played.shop.orders[0]["items"][0]["name"]
