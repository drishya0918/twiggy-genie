"""Reads allergies out of a message in code, in English and Hindi.

The model also reports allergies, but a model can miss one: it once read "anda allergy hai,
egg fried rice please" as a plain order for egg fried rice. So this reads the same words
with rules, and the two results are added together. Blocking too much costs a dish;
blocking too little could cost a life.
"""

from __future__ import annotations

import re

from genie.hindi import romanise
from twiggy_api.policy.ontology import CANONICAL, resolve_user_allergens

_NOT = re.compile(r"\b(?:not|no|never|nahi|without)\s+(?:an?\s+|any\s+)?allerg\w*(?:\s+to\b)?"
                  r"|\ballerg\w*\s+(?:nahi|nahin)\b")  # fmt: skip
# "allergic to X", "can't have X": the food comes after.
_AFTER = re.compile(
    r"\ballerg\w*\s+(?:to|from)\b|\bintoleran\w*\s+(?:to|of)\b"
    r"|\b(?:can'?t|cannot|can not|must not|mustn'?t|not allowed to)\s+(?:have|eat|take|touch)\b"
)
# "X allergy hai", "X nahi kha sakta", "X makes me ill": the food comes before.
_BEFORE = re.compile(
    r"\ballerg\w*|\bintoleran\w*|\b(?:nahi|nahin|nai)\s+kha\w*|\bmakes? me (?:ill|sick|unwell)\b"
)
_COELIAC = re.compile(r"\bc(?:o)?eliac\b")
# "no peanuts", "without dairy", "gluten free". Only for allergens by name: "no paneer" is a
# preference about paneer, not a request to avoid all dairy.
_PLAIN = "|".join(sorted((c.replace("_", " ") for c in CANONICAL | {"nut"}), key=len)[::-1])
_NAMED = re.compile(
    rf"\b(?:no|without|avoid|bina)\s+(?:any\s+)?({_PLAIN})s?\b|\b({_PLAIN})s?[\s-]*free\b"
)
_NEW_THOUGHT = re.compile(r"\b(?:get|give|order|want|but|so|please|show|find|add|i|can|could|me)\b")
_WORD = re.compile(r"[a-z]+")
_JOINERS = frozenset(["and", "or", "nor", "any", "all", "aur", "ya", "kind", "of", "also"])
_WORDS_BEFORE = 5


def _codes(words: list[str]) -> set[str]:
    found: set[str] = set()
    for i, word in enumerate(words):
        found |= resolve_user_allergens([word]).codes
        if word == "tree" and words[i + 1 : i + 2]:
            found |= resolve_user_allergens(["tree nut"]).codes
    return found


def _list_after(text: str) -> list[str]:
    """The foods right after the cue: "nuts, milk and eggs" but not "nuts, get me paneer"."""
    out: list[str] = []
    for i, part in enumerate(text.split(",")):
        words = _WORD.findall(_NEW_THOUGHT.split(part)[0])
        is_list = all(w in _JOINERS or _codes([w]) for w in _WORD.findall(part))
        if i and not is_list:
            break
        out += words
    return out


def stated_allergens(message: str) -> set[str]:
    """Allergen codes the person says they must avoid. Empty when they mention none."""
    text = _NOT.sub(" ; ", romanise(message).lower().replace("’", "'"))
    found: set[str] = set()
    cue = False
    for sentence in re.split(r"[.;!?\n]", text):
        for hit in _AFTER.finditer(sentence):
            cue = True
            found |= _codes(_list_after(sentence[hit.end() :]))
        for hit in _BEFORE.finditer(_AFTER.sub(" , ", sentence)):
            cue = True
            before = _AFTER.sub(" , ", sentence)[: hit.start()].split(",")[-1]
            found |= _codes(_WORD.findall(before)[-_WORDS_BEFORE:])
    for named, free in _NAMED.findall(text):
        found |= resolve_user_allergens([named or free]).codes
    if _COELIAC.search(text):
        found.add("gluten")
    if cue and not found:
        # They mention an allergy but we can't tell to what: treat every food word as one.
        found = _codes(_WORD.findall(text))
    return found
