"""Words for the user. Wording comes from the model; every number has to come from facts.

The reply is released sentence by sentence. A sentence that states a number missing from
the verified facts, or claims an order was placed when it wasn't, is dropped before the
user sees it. If the model fails or nothing survives, a plain template takes over.
"""

from __future__ import annotations

import json
import re
from collections.abc import AsyncIterator
from importlib.resources import files
from typing import Any

from genie.llm import LLM, ChatMessages, ModelUnavailableError
from genie.state import Message

PROMPT_VERSION = "system_v1"
SYSTEM_PROMPT = (files("genie") / "prompts" / f"{PROMPT_VERSION}.md").read_text(encoding="utf-8")
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
# Needs the space after the full stop: "rated 4." may be the first half of "rated 4.9".
_SENTENCE = re.compile(r"(.+?[.!?।]\s+|.+?\n+)", re.S)
_CLAIM = re.compile(
    r"\b(order(ed)?|it)('s| is| has been| was)? (now )?(placed|confirmed)\b|"
    r"\bI('ve| have)? (placed|ordered|confirmed)\b",
    re.I,
)


_ON_ITS_WAY = re.compile(r"\b(on (its|the) way|out for delivery|being delivered)\b", re.I)
_NUMBERED_NAME = re.compile(r"(?:[A-Z][a-z]+ )+\d+")


_HINDI = re.compile(
    r"[\u0900-\u097f]|\b(hai|hain|kuch|chahiye|karo|kar|kya|mujhe|mera|meri|nahi|nahin|aur|ke|"
    r"ka|ki|ko|se|bhai|yaar|khana|bhej|dikhao|accha|theek|sasta|meetha|teekha|andar|wala|wali|kal|aaj|raat|baje|subah|shaam|dopahar|dena|bhejna)\b",
    re.I,
)


def language(text: str) -> str:
    """Decided by code: asked to choose, the model answered plain English in Hinglish."""
    if re.search(r"[\u0900-\u097f]", text):
        return "simple Hindi, in Devanagari"
    return "simple Hinglish, in Latin letters" if len(_HINDI.findall(text)) >= 2 else "English"


def _plain(text: str) -> str:
    """Models like invisible spaces ("Chaat House\u202f49") that hide a name from the guard."""
    return re.sub(r"[\u00a0\u2007\u2009\u200a\u202f]", " ", text).replace("\u2011", "-")


def _numbers(text: str) -> set[float]:
    return {float(n.replace(",", "")) for n in _NUMBER.findall(text)}


def grounded(sentence: str, facts: dict[str, Any], user_text: str) -> bool:
    if _CLAIM.search(sentence) and "order_placed" not in facts:
        return "?" in sentence  # "Should I get it placed?" is fine; a claim isn't
    if _ON_ITS_WAY.search(sentence) and facts.get("order_status") != "OUT_FOR_DELIVERY":
        return False
    # Restaurants are called things like "Biryani Express 31". That 31 is only a name: it
    # may appear inside the full name, but must never pass for a price or a time.
    source = json.dumps(facts, ensure_ascii=False)
    for name in sorted(set(_NUMBERED_NAME.findall(source)), key=len, reverse=True):
        source = source.replace(name, "")
        sentence = sentence.replace(name, "")
    return _numbers(sentence) <= _numbers(source) | _numbers(user_text)


def build_messages(facts: dict[str, Any], user_text: str, history: list[Message]) -> ChatMessages:
    recent = "\n".join(f"{m.role}: {m.content[:200]}" for m in history[-4:])
    body = (
        f"FACTS:\n{json.dumps(facts, ensure_ascii=False)}\n\n"
        f"Reply in {language(user_text)}.\n\n"
        f"Recent messages:\n{recent or '(none)'}\n\nUser's message: {user_text[:600]}"
    )
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": body}]


async def write_reply(
    llm: LLM, facts: dict[str, Any], user_text: str, history: list[Message]
) -> AsyncIterator[str]:
    """Yield checked sentences. Always yields something."""
    said = ""
    buffer = ""
    try:
        async for token in llm.stream("reply", build_messages(facts, user_text, history)):
            buffer += _plain(token)
            while match := _SENTENCE.match(buffer):
                sentence, buffer = match.group(1), buffer[match.end() :]
                if grounded(sentence, facts, user_text):
                    said += sentence
                    yield sentence
        if buffer.strip() and grounded(buffer, facts, user_text):
            said += buffer
            yield buffer
    except ModelUnavailableError:
        pass
    if not said.strip():
        yield fallback(facts)
    elif "awaiting_yes" in facts and "?" not in said:
        yield " Shall I place the order?"


def fallback(facts: dict[str, Any]) -> str:
    """Plain words for when the model is unavailable. Covers every fact a turn can set."""
    parts: list[str] = []
    if blocked := facts.get("blocked"):
        parts.append(f"{blocked[0]['dish']} isn't safe for you: {blocked[0]['why']}")
    if name := facts.get("restaurant_not_found"):
        parts.append(f"I couldn't find a restaurant called {name}.")
    if "over_budget" in facts:
        parts.append("Nothing fits that budget once fees and taxes are included.")
    if kind := facts.get("none_in_this_city"):
        parts.append(f"No restaurant here makes {str(kind).lower()} right now.")
    if "nothing_found" in facts and "none_in_this_city" not in facts:
        parts.append("I couldn't find anything open that matches all of that.")
    if problem := facts.get("problem"):
        parts.append(str(problem))
    if "nothing_cheaper" in facts:
        parts.append("This is already the lowest price I can find.")
    if "eta_missed" in facts:
        parts.append("It will take longer than you asked for.")
    if facts.get("cart"):
        parts.append("Your cart is ready.")
    if about := facts.get("about_restaurant"):
        parts.append(str(about))
    if facts.get("alternatives"):
        parts.append("Here are some options that are safe for you.")
    if "awaiting_yes" in facts:
        parts.append("Shall I place the order?")
    return " ".join(parts) or "I can help you find food, change your cart or track an order."
