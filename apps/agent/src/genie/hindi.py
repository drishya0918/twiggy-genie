"""Hindi in Devanagari, spelled in Latin letters, so every safety rule can read it.

Voice input in Hindi arrives in Devanagari. Allergies, budgets and above all a "no" must
mean the same in either script. Words we don't know are kept as they are: the rules treat
an unknown word as a reason not to act, never as nothing.
"""

from __future__ import annotations

import re
import unicodedata

DEVANAGARI = re.compile(r"[\u0900-\u097f]")
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_WORDS = {
    # yes, no and doing
    "हाँ": "haan", "हां": "haan", "जी": "ji", "ठीक": "theek", "है": "hai", "हैं": "hain",
    "नहीं": "nahi", "नही": "nahi", "ना": "nahi", "मत": "mat", "रुको": "wait", "रहने": "rehne",
    "करो": "karo", "कर": "kar", "दो": "do", "दीजिए": "do", "मंगवा": "mangwa", "मँगवा": "mangwa",
    "मंगा": "mangwa", "भेज": "bhej", "ऑर्डर": "order", "आर्डर": "order", "कैंसल": "cancel",
    # allergies and limits
    "एलर्जी": "allergy", "एलर्जिक": "allergic", "से": "se", "के": "ke", "तक": "tak",
    "अंदर": "andar", "कम": "kam", "नीचे": "neeche", "बिना": "bina", "खा": "kha", "खाता": "khata",
    "खाती": "khati", "रुपये": "rupaye", "रुपए": "rupaye", "मुझे": "mujhe", "और": "aur", "या": "ya",
    "सस्ता": "sasta", "सस्ती": "sasti", "सस्ते": "saste",
    # hunger
    "भूख": "bhook", "भूखा": "bhookha", "खाना": "khana", "चाहिए": "chahiye",
    # times
    "बजे": "baje", "रात": "raat", "शाम": "shaam", "सुबह": "subah", "दोपहर": "dopahar",
    "कल": "kal", "आज": "aaj", "घंटे": "ghante", "बाद": "baad", "को": "ko",
    # foods that carry an allergen
    "मूंगफली": "moongphali", "मूँगफली": "moongphali", "काजू": "kaju", "बादाम": "badam",
    "पिस्ता": "pista", "अखरोट": "akhrot", "दूध": "doodh", "दही": "dahi", "पनीर": "paneer",
    "घी": "ghee", "मक्खन": "makhan", "मलाई": "malai", "अंडा": "anda", "अंडे": "anda",
    "अण्डा": "anda", "गेहूं": "wheat", "गेहूँ": "wheat", "आटा": "atta", "आटे": "atta",
    "मैदा": "maida", "मैदे": "maida", "सूजी": "suji", "सोया": "soya", "मछली": "machli",
    "झींगा": "jhinga", "झींगे": "jhinga", "केकड़ा": "crab", "तिल": "til", "सरसों": "sarson",
}  # fmt: skip
_BY_FORM = {unicodedata.normalize("NFC", k): v for k, v in _WORDS.items()}


def romanise(text: str) -> str:
    """Known Hindi words in Latin letters. Everything else is left untouched."""
    if not DEVANAGARI.search(text):
        return text
    text = unicodedata.normalize("NFC", text).translate(_DIGITS).replace("।", ". ")
    return re.sub(r"[\u0900-\u097f]+", lambda m: _BY_FORM.get(m.group(), m.group()), text)
