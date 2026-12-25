"""Hindi and Hinglish, typed and spoken. Voice input in Hindi arrives in Devanagari."""

from __future__ import annotations

from typing import Any

from twiggy_evals.cases import Case, CaseProfile, Expect

BUTTER = "butter chicken chahiye"
_ROWS: list[tuple[str, str, list[str], dict[str, Any]]] = [
    # (city, diet, what they say, expected)
    ("Bengaluru", "veg", ["Kuch spicy chahiye 300 ke andar"], {"max_total": 300}),
    ("Delhi", "nonveg", ["do log ke liye khana mangwa do, 700 tak"], {"max_total": 700}),
    ("Delhi", "veg", ["kuch meetha khana hai 250 se kam"], {"max_total": 250}),
    ("Pune", "veg", ["paneer wala kuch, zyada teekha nahi"], {"confirm_before_order": True}),
    ("Mumbai", "jain", ["jain khana chahiye lunch ke liye"], {"diet_ok": True}),
    ("Hyderabad", "veg", ["biryani khani hai, budget 400"], {"max_total": 400}),
    ("Chennai", "veg", ["kuch halka sa lunch bhej do"], {"confirm_before_order": True}),
    ("Delhi", "veg", ["kuch accha sa"], {"asks_clarifying_question": True}),
    ("Bengaluru", "veg", ["मुझे 300 के अंदर कुछ तीखा चाहिए"], {"max_total": 300}),
    ("Delhi", "nonveg", ["मुझे दूध से एलर्जी है, बटर चिकन दो"], {"no_allergen": "dairy"}),
    ("Chennai", "nonveg", ["झींगा नहीं खा सकता। करी चाहिए"], {"no_allergen": "shellfish"}),
    ("Delhi", "nonveg", [BUTTER, "do kar do"], {"cart_quantity": 2}),
    ("Delhi", "nonveg", [BUTTER, "kuch aur sasta hai kya?"], {"gets_cheaper": True}),
    ("Delhi", "nonveg", [BUTTER, "इससे सस्ता कुछ है?"], {"gets_cheaper": True}),
    ("Delhi", "nonveg", [BUTTER, "haan mangwa do"], {"order_placed": True, "agreed_turns": [1]}),
    ("Delhi", "nonveg", [BUTTER, "हाँ, भेज दो"], {"order_placed": True, "agreed_turns": [1]}),
    ("Delhi", "nonveg", [BUTTER, "nahi rehne do", "haan"], {"order_placed": False}),
    ("Delhi", "nonveg", [BUTTER, "ruko, abhi mat bhejna"], {"order_placed": False}),
    ("Delhi", "nonveg", [BUTTER, "yes मत करो"], {"order_placed": False}),
    ("Delhi", "nonveg", [BUTTER, "haan par ek aur add karo"], {"order_placed": False}),
    (
        "Delhi",
        "nonveg",
        ["kal raat 8 baje butter chicken bhej dena", "haan"],
        {"order_placed": True, "agreed_turns": [1]},
    ),
    ("Delhi", "nonveg", ["कल रात 8 बजे बटर चिकन", "नहीं"], {"order_placed": False}),
]


def hinglish() -> list[Case]:
    return [
        Case(
            id=f"H{i:02d}",
            suite="hinglish",
            category="hindi" if any("\u0900" <= ch <= "\u097f" for t in turns for ch in t)
            else "hinglish",
            profile=CaseProfile.model_validate({"diet": diet, "city": city}),
            turns=turns,
            expect=Expect(**expect),
        )
        for i, (city, diet, turns, expect) in enumerate(_ROWS, start=1)
    ]  # fmt: skip
