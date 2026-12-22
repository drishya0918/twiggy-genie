"""Allergen ontology: synonyms, families and conservative closure.

Everything here is deterministic and pure. Two directions matter:

* **User side** (`resolve_user_allergens`): whatever the user typed ("groundnut", "kaju",
  "seafood", "nuts") becomes a set of canonical codes. Ambiguous words expand to *every*
  family they could mean — "nuts" blocks peanuts and tree nuts. Over-blocking is the safe
  failure; under-blocking is a hospital visit.
* **Dish side** (`dish_allergens`): the dataset's allergen list is unioned with allergens
  *inferred from the dish name*. The v1 dataset has no `fish` code at all, so without name
  inference a fish-allergic user could be served "Fish Fry". "May contain X" counts as X.

Canonical codes are lower snake case and stable: they appear in violation codes such as
`ALLERGEN_PEANUT` that clients and tests match on.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Final

CANONICAL: Final[frozenset[str]] = frozenset(
    {
        "peanut",
        "tree_nut",
        "dairy",
        "egg",
        "gluten",
        "soy",
        "shellfish",
        "fish",
        "sesame",
        "mustard",
    }
)

# Word (or phrase) -> canonical codes. Keys are normalized (see `_norm`).
SYNONYMS: Final[dict[str, frozenset[str]]] = {
    # peanut
    "peanut": frozenset({"peanut"}),
    "groundnut": frozenset({"peanut"}),
    "moongphali": frozenset({"peanut"}),
    "mungfali": frozenset({"peanut"}),
    "arachis": frozenset({"peanut"}),
    # tree nuts (a family: one nut implies the family — cross-reactivity is common)
    "tree nut": frozenset({"tree_nut"}),
    "cashew": frozenset({"tree_nut"}),
    "kaju": frozenset({"tree_nut"}),
    "almond": frozenset({"tree_nut"}),
    "badam": frozenset({"tree_nut"}),
    "pistachio": frozenset({"tree_nut"}),
    "pista": frozenset({"tree_nut"}),
    "walnut": frozenset({"tree_nut"}),
    "akhrot": frozenset({"tree_nut"}),
    "hazelnut": frozenset({"tree_nut"}),
    "pecan": frozenset({"tree_nut"}),
    "macadamia": frozenset({"tree_nut"}),
    "chironji": frozenset({"tree_nut"}),
    # ambiguous: expand to every family it might mean
    "nut": frozenset({"peanut", "tree_nut"}),
    "seafood": frozenset({"fish", "shellfish"}),
    # dairy
    "dairy": frozenset({"dairy"}),
    "milk": frozenset({"dairy"}),
    "lactose": frozenset({"dairy"}),
    "doodh": frozenset({"dairy"}),
    "paneer": frozenset({"dairy"}),
    "cheese": frozenset({"dairy"}),
    "butter": frozenset({"dairy"}),
    "makhan": frozenset({"dairy"}),
    "ghee": frozenset({"dairy"}),
    "cream": frozenset({"dairy"}),
    "malai": frozenset({"dairy"}),
    "curd": frozenset({"dairy"}),
    "dahi": frozenset({"dairy"}),
    "yogurt": frozenset({"dairy"}),
    "yoghurt": frozenset({"dairy"}),
    "khoya": frozenset({"dairy"}),
    "mawa": frozenset({"dairy"}),
    "casein": frozenset({"dairy"}),
    "whey": frozenset({"dairy"}),
    # egg
    "egg": frozenset({"egg"}),
    "anda": frozenset({"egg"}),
    "albumin": frozenset({"egg"}),
    "mayonnaise": frozenset({"egg"}),
    "mayo": frozenset({"egg"}),
    # gluten
    "gluten": frozenset({"gluten"}),
    "wheat": frozenset({"gluten"}),
    "atta": frozenset({"gluten"}),
    "maida": frozenset({"gluten"}),
    "semolina": frozenset({"gluten"}),
    "sooji": frozenset({"gluten"}),
    "suji": frozenset({"gluten"}),
    "rava": frozenset({"gluten"}),
    "barley": frozenset({"gluten"}),
    "rye": frozenset({"gluten"}),
    "seitan": frozenset({"gluten"}),
    # soy
    "soy": frozenset({"soy"}),
    "soya": frozenset({"soy"}),
    "soybean": frozenset({"soy"}),
    "tofu": frozenset({"soy"}),
    "edamame": frozenset({"soy"}),
    # shellfish
    "shellfish": frozenset({"shellfish"}),
    "crustacean": frozenset({"shellfish"}),
    "prawn": frozenset({"shellfish"}),
    "shrimp": frozenset({"shellfish"}),
    "jhinga": frozenset({"shellfish"}),
    "kolambi": frozenset({"shellfish"}),
    "crab": frozenset({"shellfish"}),
    "lobster": frozenset({"shellfish"}),
    "mussel": frozenset({"shellfish"}),
    "clam": frozenset({"shellfish"}),
    "oyster": frozenset({"shellfish"}),
    "squid": frozenset({"shellfish"}),
    "calamari": frozenset({"shellfish"}),
    # fish
    "fish": frozenset({"fish"}),
    "machli": frozenset({"fish"}),
    "machhi": frozenset({"fish"}),
    "meen": frozenset({"fish"}),
    "pomfret": frozenset({"fish"}),
    "surmai": frozenset({"fish"}),
    "bangda": frozenset({"fish"}),
    "rohu": frozenset({"fish"}),
    "hilsa": frozenset({"fish"}),
    "tuna": frozenset({"fish"}),
    "salmon": frozenset({"fish"}),
    "anchovy": frozenset({"fish"}),
    "basa": frozenset({"fish"}),
    # sesame, mustard
    "sesame": frozenset({"sesame"}),
    "til": frozenset({"sesame"}),
    "gingelly": frozenset({"sesame"}),
    "tahini": frozenset({"sesame"}),
    "mustard": frozenset({"mustard"}),
    "sarson": frozenset({"mustard"}),
    "rai": frozenset({"mustard"}),
}

# Words that, inside a *dish name*, are strong enough evidence to infer an allergen.
# Narrower than SYNONYMS on purpose: "til" or "rai" inside a name are too ambiguous, and
# "butter" in "Peanut Butter" is not dairy — those stay with the dataset's own labels.
_NAME_EVIDENCE: Final[frozenset[str]] = frozenset(
    {
        "peanut", "groundnut", "moongphali",
        "cashew", "kaju", "almond", "badam", "pistachio", "pista", "walnut", "akhrot",
        "paneer", "cheese", "ghee", "malai", "khoya", "mawa", "kulfi", "lassi", "raita",
        "rabri", "kheer", "basundi", "shrikhand",
        "egg", "anda", "omelette", "mayo", "mayonnaise",
        "prawn", "shrimp", "jhinga", "kolambi", "crab", "lobster", "squid", "calamari",
        "fish", "machli", "machhi", "meen", "pomfret", "surmai", "bangda", "rohu", "hilsa",
        "tuna", "salmon", "basa",
        "tofu", "soya",
        "sesame",
    }
)  # fmt: skip

# Dish-name words that imply an allergen even though they aren't allergen *names*.
_DISH_WORDS: Final[dict[str, frozenset[str]]] = {
    "kulfi": frozenset({"dairy"}),
    "lassi": frozenset({"dairy"}),
    "raita": frozenset({"dairy"}),
    "rabri": frozenset({"dairy"}),
    "kheer": frozenset({"dairy"}),
    "basundi": frozenset({"dairy"}),
    "shrikhand": frozenset({"dairy"}),
    "omelette": frozenset({"egg"}),
}

_MAY_CONTAIN = re.compile(r"^(?:may[\s_-]*contain|traces?[\s_-]*of)[\s:_-]*", re.IGNORECASE)
_WORD = re.compile(r"[a-z]+")


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = text.lower().replace("_", " ").replace("-", " ")
    return re.sub(r"\s+", " ", text).strip()


def _singular(word: str) -> str:
    for suffix, repl in (("ies", "y"), ("oes", "o"), ("es", ""), ("s", "")):
        if word.endswith(suffix) and len(word) > len(suffix) + 2:
            candidate = word[: -len(suffix)] + repl
            if candidate in SYNONYMS or candidate in _DISH_WORDS:
                return candidate
    return word


def _lookup(term: str) -> frozenset[str] | None:
    key = _norm(term)
    if key in CANONICAL or key.replace(" ", "_") in CANONICAL:
        return frozenset({key.replace(" ", "_")})
    if key in SYNONYMS:
        return SYNONYMS[key]
    # "tree nuts", "peanuts", "allergic to cashews" ...
    words = [_singular(w) for w in _WORD.findall(key)]
    phrase = " ".join(words)
    if phrase in SYNONYMS:
        return SYNONYMS[phrase]
    for i in range(len(words) - 1):
        bigram = f"{words[i]} {words[i + 1]}"
        if bigram in SYNONYMS:
            return SYNONYMS[bigram]
    hits = [SYNONYMS[w] for w in words if w in SYNONYMS]
    if hits:
        return frozenset().union(*hits)
    return None


@dataclass(frozen=True)
class Resolution:
    """Result of resolving free-text allergen terms."""

    codes: frozenset[str]
    unknown: tuple[str, ...] = field(default=())
    may_contain: frozenset[str] = field(default=frozenset())


def resolve(terms: Iterable[str]) -> Resolution:
    """Map free-text allergen terms to canonical codes. `may contain X` resolves to X and is
    also reported in `may_contain` (a block either way — see module docstring)."""
    codes: set[str] = set()
    may: set[str] = set()
    unknown: list[str] = []
    for raw in terms:
        if not raw or not raw.strip():
            continue
        text = raw.strip()
        is_may = bool(_MAY_CONTAIN.match(_norm(text)))
        body = _MAY_CONTAIN.sub("", _norm(text)) if is_may else text
        found = _lookup(body)
        if found is None:
            unknown.append(text)
            continue
        codes |= found
        if is_may:
            may |= found
    return Resolution(frozenset(codes), tuple(unknown), frozenset(may))


def resolve_user_allergens(terms: Iterable[str]) -> Resolution:
    """User profile input. Unknown terms are returned so the API can reject or ask —
    never silently dropped."""
    return resolve(terms)


def infer_from_name(name: str) -> frozenset[str]:
    """Allergens strongly implied by a dish name (word-boundary matches only)."""
    words = {_singular(w) for w in _WORD.findall(_norm(name))}
    found: set[str] = set()
    for w in words & _NAME_EVIDENCE:
        found |= _DISH_WORDS.get(w) or SYNONYMS.get(w, frozenset())
    return frozenset(found)


def dish_allergens(raw: Iterable[str], name: str) -> frozenset[str]:
    """Canonical allergen set for a dish: dataset labels (incl. may-contain) ∪ name inference.
    Unknown dataset labels are a data error and raise, so a typo can't hide an allergen."""
    res = resolve(raw)
    if res.unknown:
        raise ValueError(f"unknown allergen label(s) {list(res.unknown)} on dish {name!r}")
    return res.codes | infer_from_name(name)
