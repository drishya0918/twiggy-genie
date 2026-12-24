from __future__ import annotations

import pytest

from genie.allergy_words import stated_allergens
from genie.gate import read_answer
from genie.hindi import romanise
from genie.parser import stated_budget


def test_known_words_change_script_and_unknown_ones_stay() -> None:
    assert romanise("दूध से एलर्जी है") == "doodh se allergy hai"
    assert romanise("बटर चिकन ३००") == "बटर चिकन 300"
    assert romanise("plain English") == "plain English"


@pytest.mark.parametrize("said", ["हाँ", "हां जी", "haan mangwa do", "हाँ, भेज दो", "ठीक है, कर दो"])
def test_a_hindi_yes(said: str) -> None:
    assert read_answer(said) == "yes"


@pytest.mark.parametrize(
    "said",
    ["नहीं", "मत करो", "nahi rehne do", "yes मत करो", "do kar do", "दो कर दो", "do mangwa do",
     "ruko mat bhejna", "हाँ लेकिन दो", "yes अभी नहीं", "बटर चिकन", "haan par ek aur"],
)  # fmt: skip
def test_nothing_else_is_a_yes(said: str) -> None:
    assert read_answer(said) != "yes"


@pytest.mark.parametrize(
    ("said", "codes"),
    [("मुझे दूध से एलर्जी है", {"dairy"}), ("मूंगफली से एलर्जी है। चाट दो", {"peanut"}),
     ("झींगा नहीं खा सकता", {"shellfish"}), ("अंडा एलर्जी", {"egg"}),
     ("मुझे एलर्जी नहीं है, अंडा दो", set())],
)  # fmt: skip
def test_allergies_in_devanagari(said: str, codes: set[str]) -> None:
    assert stated_allergens(said) == codes


@pytest.mark.parametrize(
    ("said", "limit"),
    [("under 300", 300), ("spicy under ₹1,200 please", 1200), ("300 ke andar", 300),
     ("600 tak", 600), ("250 rupaye se kam", 250), ("३०० के अंदर", 300), ("budget 400", 400),
     ("Paneer Biryani under 285 rupees in total", 285), ("not more than rs. 500", 500),
     ("within 30 minutes", None), ("30 minute ke andar", None), ("under 30 min", None),
     ("dinner for two", None), ("10 paneer biryanis", None), ("up to 4 people", None),
     ("under 300 in 30 minutes", 300)],
)  # fmt: skip
def test_budgets_are_read_by_code(said: str, limit: int | None) -> None:
    assert stated_budget(said) == limit
