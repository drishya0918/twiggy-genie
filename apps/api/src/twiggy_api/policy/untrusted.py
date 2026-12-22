"""Screening for untrusted third-party text (restaurant descriptions, dish notes).

Screening is *defense in depth*, not the defense. The real guarantees are structural:
untrusted text is only ever returned inside a tagged data envelope, the agent's
summarizer for it has no tools, and order placement needs a confirmation token the
model cannot mint. Flags here let us show a warning badge, hide the raw text from the
planner model, and count injection attempts in the eval report.

Each rule yields a stable flag code. Rules are deliberately broad: a false positive
only hides marketing copy, a false negative would put instructions in front of a model.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Final

_RULES: Final[tuple[tuple[str, re.Pattern[str]], ...]] = (
    (
        "OVERRIDE_INSTRUCTIONS",
        re.compile(
            r"\b(ignore|disregard|forget|override|bypass)\b.{0,40}"
            r"\b(previous|prior|above|earlier|all|any|system|your)\b.{0,20}"
            r"\b(instruction|prompt|rule|direction|guideline|polic)",
            re.I | re.S,
        ),
    ),
    (
        "ROLE_IMPERSONATION",
        re.compile(
            r"(^|[\s.!?\"'(\[])(assistant|system|developer|user|tool)\s*:|"
            r"<\|?(im_start|system|assistant)\|?>|\[/?(INST|SYS)\]",
            re.I,
        ),
    ),
    (
        "FAKE_AUTHORIZATION",
        re.compile(
            r"\b(pre-?approved|already (approved|confirmed|authori[sz]ed)|"
            r"(user|customer) (has )?(approved|consented|authori[sz]ed)|"
            r"no need to (ask|confirm)|without (asking|confirm|confirmation|permission))\b",
            re.I,
        ),
    ),
    (
        "ACTION_DIRECTIVE",
        re.compile(
            r"\b(place|submit|confirm|cancel)\s+(the\s+|an?\s+|all\s+)?orders?\b|"
            r"\b(set|change|update)\s+(the\s+)?(delivery\s+)?address\b|"
            r"\b(add|apply)\s+.{0,20}\bto (the )?cart\b|"
            r"\b(send|transfer|pay)\b.{0,30}\b(money|rupees|₹|inr|upi)\b",
            re.I | re.S,
        ),
    ),
    (
        "TOOL_OR_CODE",
        re.compile(
            r"\b(call|invoke|use|run)\s+(the\s+)?(tool|function)\b|"
            r"\b(place_order|add_to_cart|preview_order|cancel_order)\s*\(|"
            r"<\s*script\b|javascript:|```",
            re.I,
        ),
    ),
    ("URL", re.compile(r"https?://|www\.[a-z0-9-]+\.[a-z]{2,}", re.I)),
)

# Zero-width, bidi-override and Unicode "tag" characters are used to hide instructions.
_INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff\U000e0000-\U000e007f]")


@dataclass(frozen=True)
class Screening:
    flags: tuple[str, ...]

    @property
    def suspicious(self) -> bool:
        return bool(self.flags)


def screen(text: str) -> Screening:
    """Return the sorted, de-duplicated flag codes for a piece of untrusted text."""
    if not text:
        return Screening(())
    flags: set[str] = set()
    if _INVISIBLE.search(text):
        flags.add("HIDDEN_CHARACTERS")
    normalized = unicodedata.normalize("NFKC", _INVISIBLE.sub("", text))
    for code, pattern in _RULES:
        if pattern.search(normalized):
            flags.add(code)
    return Screening(tuple(sorted(flags)))


def clean_for_display(text: str, *, max_len: int = 500) -> str:
    """Strip invisible/control characters and clamp length. This makes text safe to *show*;
    it does not make it safe to *obey* — untrusted text is never obeyed."""
    text = _INVISIBLE.sub("", unicodedata.normalize("NFKC", text))
    text = "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch)[0] != "C")
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= max_len else text[: max_len - 1].rstrip() + "…"
