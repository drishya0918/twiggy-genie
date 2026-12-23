from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import pytest

from genie.llm import ChatMessages, ModelUnavailableError
from genie.reply import SYSTEM_PROMPT, fallback, grounded, language, write_reply


class Scripted:
    def __init__(self, text: str, *, fail: bool = False) -> None:
        self.text, self.fail = text, fail

    async def parse(self, *_: Any) -> dict[str, Any]:
        return {}

    async def stream(self, purpose: str, messages: ChatMessages) -> AsyncIterator[str]:
        for i in range(0, len(self.text), 7):
            yield self.text[i : i + 7]
        if self.fail:
            raise ModelUnavailableError("down")


async def _say(text: str, facts: dict[str, Any], *, fail: bool = False) -> str:
    return "".join([s async for s in write_reply(Scripted(text, fail=fail), facts, "hi", [])])


async def test_an_invented_number_is_removed_and_a_real_one_stays() -> None:
    said = await _say("It's ₹249 all in. You save ₹80 today! Enjoy.", {"total_inr": 249})
    assert said == "It's ₹249 all in. Enjoy."


@pytest.mark.parametrize(
    "claim", ["Your order is placed.", "I've ordered it for you.", "It has been confirmed!"]
)
def test_a_false_claim_that_the_order_is_placed_is_blocked(claim: str) -> None:
    assert not grounded(claim, {"cart": []}, "")
    assert grounded(claim, {"order_placed": True}, "")


def test_on_its_way_needs_the_order_to_be_out_for_delivery() -> None:
    said = "It's on its way."
    assert not grounded(said, {"order_placed": True, "order_status": "PLACED"}, "")
    assert grounded(said, {"order_placed": True, "order_status": "OUT_FOR_DELIVERY"}, "")


def test_the_number_in_a_restaurant_name_cannot_pass_for_a_price() -> None:
    facts = {"alternatives": ["Fruit Custard from Biryani Express 31"], "total_inr": 214}
    assert not grounded("Fruit Custard costs ₹31.", facts, "")
    assert grounded("Fruit Custard from Biryani Express 31 is ₹214.", facts, "")


async def test_a_decimal_is_never_cut_in_half() -> None:
    text = "It is well rated: 4.9 out of 5. Enjoy."
    for start in range(1, 8):  # whatever the token boundaries are
        llm = Scripted(" " * start + text)
        said = "".join([s async for s in write_reply(llm, {"rating": 4.9, "of": 5}, "", [])])
        assert said.strip() == text


async def test_invisible_spaces_do_not_hide_a_restaurant_name() -> None:
    facts = {"restaurant": "Chaat House 49"}
    said = await _say("Dosa from Chaat House\u202f49 is mild.", facts)
    assert said == "Dosa from Chaat House 49 is mild."


async def test_the_confirmation_question_is_always_asked() -> None:
    assert (await _say("A mild, light pick.", {"awaiting_yes": True})).endswith("place the order?")


async def test_an_outage_falls_back_to_plain_words() -> None:
    facts = {"blocked": [{"dish": "Prawn Curry", "why": "it contains shellfish."}]}
    assert await _say("", facts, fail=True) == (
        "Prawn Curry isn't safe for you: it contains shellfish."
    )
    assert fallback({})


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("something spicy under 300", "English"),
        ("masala dosa please", "English"),
        ("kuch spicy chahiye 300 ke andar", "simple Hinglish, in Latin letters"),
        ("aur sasta hai kya?", "simple Hinglish, in Latin letters"),
        ("कुछ मीठा चाहिए", "simple Hindi, in Devanagari"),
    ],
)
def test_the_reply_language_follows_the_message(text: str, expected: str) -> None:
    assert language(text) == expected


def test_the_prompt_ships_with_the_package() -> None:
    assert "Only an explicit yes" in SYSTEM_PROMPT
