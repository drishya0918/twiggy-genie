"""Reads "at 8", "tomorrow at 1pm" and "raat 8 baje" in code.

The model is never asked for a time. The words are also taken out of the message before the
model sees it, so "make it at 8" can't be read as eight plates.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from genie.hindi import romanise

IST = ZoneInfo("Asia/Kolkata")
LEAD = timedelta(minutes=2)  # the server's own minimum

_CLOCK = re.compile(
    r"\b(?:(?:at|by|around|for|@)\s+)?(?P<h>\d{1,2})(?:[:.](?P<m>\d{2}))?\s*"
    r"(?P<half>am|pm|a\.m\.?|p\.m\.?|baje|o'?clock)(?!\w)"
    r"|\bat\s+(?P<h2>\d{1,2})(?:[:.](?P<m2>\d{2}))?\b"
    r"(?!\s*(?:%|rs|rupees|star|min|people|km|₹|plates?|or\b|to\b|-))"
)
_AFTER = re.compile(
    r"(?<!arrive )(?<!arrives )(?<!here )(?<!deliver )(?<!delivered )"
    r"\b(?:in|after)\s+(\d{1,2})\s+hours?\b|\b(\d{1,2})\s+hours?\s+from now\b"
    r"|\b(\d{1,2})\s+ghante\s+(?:baad|mein|me)\b"
)
_DAY = re.compile(r"\b(?:(?P<today>today|tonight|aaj)|(?P<next>tomorrow|kal))\b")
_MORNING = re.compile(r"\b(?:morning|subah|breakfast|nashta)\b")
_NOON = re.compile(r"\b(?:afternoon|dopahar|dopeher|lunch)\b")
_NIGHT = re.compile(r"\b(?:evening|shaam|sham|night|tonight|raat|dinner)\b")
# Words that only frame the time. "Dinner" and "lunch" stay: they say what food is wanted.
_FRAME = re.compile(
    r"\b(?:schedule (?:it|this)?|(?:in the )?(?:morning|afternoon|evening)|at night|subah|dopahar|"
    r"dopeher|shaam|sham|raat|ko|ke liye(?=\s*$))\b"
)
_NOW_INSTEAD = re.compile(r"\b(?:now instead|right now|right away|order (?:it )?now|abhi hi)\b")


@dataclass(frozen=True)
class Stated:
    at: datetime
    rest: str  # the message without the time


def _hours(hour: int, half: str, text: str) -> list[int]:
    """The hours of the day "8" could mean, most likely first."""
    if hour > 12 or hour == 0:
        return [hour]
    am, pm = hour % 12, hour % 12 + 12
    if half.startswith("a"):
        return [am]
    if half.startswith("p"):
        return [pm]
    if _MORNING.search(text):
        return [am] if hour != 12 else [12]
    if _NOON.search(text):
        return [hour] if hour in (11, 12) else [pm]
    if _NIGHT.search(text):
        return [am] if hour == 12 or hour < 4 else [pm]
    return [am, pm]


def stated_time(message: str, now: datetime, near: datetime | None = None) -> Stated | None:
    """When the person wants it ordered, or None if they gave no time. `near` is the time
    already chosen: after "tomorrow at 8", "make it 9 o'clock" still means tomorrow night."""
    text = romanise(message).lower().replace("’", "'")
    here = now.astimezone(IST)
    if hit := _AFTER.search(text):
        hours = int(next(g for g in hit.groups() if g))
        return Stated(here + timedelta(hours=hours), _without(text, hit.span()))

    hit = _CLOCK.search(text)
    if hit is None:
        return None
    hour, minute = int(hit["h"] or hit["h2"]), int(hit["m"] or hit["m2"] or 0)
    if hour > 23 or minute > 59:
        return None
    day = _DAY.search(text)
    keep = near.astimezone(IST) if near and not day else None
    first = keep.date() if keep else here.date() + timedelta(days=1 if day and day["next"] else 0)
    options = []
    for h in _hours(hour, hit["half"] or "", text):
        at = datetime.combine(first, datetime.min.time(), IST) + timedelta(hours=h, minutes=minute)
        midnight = h < 4 and _NIGHT.search(text)  # "raat 12 baje" is the coming midnight
        if (at < here + LEAD and not day) or (midnight and day):
            at += timedelta(days=1)
        if at >= here + LEAD:
            options.append(at)
    if not options:
        return None  # "today at 9" when it's already ten: better to ask than to guess
    if keep:
        chosen = min(options, key=lambda o: abs(o - keep))
        return Stated(chosen, _without(text, None, hit.group()))
    # Between 8 in the morning and 8 at night, prefer the one when people are awake.
    awake = [o for o in options if 8 <= o.hour <= 23]
    return Stated(min(awake or options), _without(_DAY.sub(" ", text), None, hit.group()))


def _without(text: str, span: tuple[int, int] | None, phrase: str = "") -> str:
    text = text[: span[0]] + " " + text[span[1] :] if span else text.replace(phrase, " ", 1)
    return re.sub(r"\s+", " ", _FRAME.sub(" ", text)).strip(" ,.")


def wants_it_now(message: str) -> bool:
    return bool(_NOW_INSTEAD.search(romanise(message).lower()))


def spoken(at: datetime, now: datetime) -> str:
    """ "8:00 pm today", "1:30 pm tomorrow", "9:00 am on Sunday"."""
    at, now = at.astimezone(IST), now.astimezone(IST)
    clock = f"{at.hour % 12 or 12}:{at.minute:02d} {'am' if at.hour < 12 else 'pm'}"
    days = (at.date() - now.date()).days
    return f"{clock} {'today' if days == 0 else 'tomorrow' if days == 1 else f'on {at:%A}'}"
