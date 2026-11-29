"""Deterministic date / time-of-day parsing for appointment requests.

No external date library is used so that behaviour is easy to explain and test.
``today`` is always passed in, which keeps every result reproducible.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from typing import Optional

from app import config

MONTHS = {"jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4,
          "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9,
          "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12}
WEEKDAYS = {"monday": 0, "mon": 0, "tuesday": 1, "tue": 1, "tues": 1, "wednesday": 2, "wed": 2,
            "thursday": 3, "thu": 3, "thur": 3, "thurs": 3, "friday": 4, "fri": 4, "saturday": 5, "sat": 5,
            "sunday": 6, "sun": 6}
_MONTH_ALT = "|".join(sorted(MONTHS, key=len, reverse=True))
_WD_ALT = "|".join(sorted(WEEKDAYS, key=len, reverse=True))

_ISO = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
_DMY = re.compile(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?\b")
_D_MON = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(%s)\b(?:[\s,]+(\d{4}))?" % _MONTH_ALT)
_MON_D = re.compile(r"\b(%s)\s+(\d{1,2})(?:st|nd|rd|th)?\b(?:[\s,]+(\d{4}))?" % _MONTH_ALT)
_WEEKDAY = re.compile(r"\b(?:(next|this|coming)\s+)?(%s)\b" % _WD_ALT)
_IN_DAYS = re.compile(r"\bin\s+(\d{1,2})\s+days?\b")
_FLEX = re.compile(r"\b(earliest|soonest|asap|as soon as possible|first available|any ?time|any day|any date|"
                   r"whenever|flexible|next available)\b")
_TIME = re.compile(r"\b(\d{1,2})(?::(\d{2}))\s*(am|pm)?\b|\b(\d{1,2})\s*(am|pm)\b")


@dataclass
class DateResult:
    start: Optional[dt.date] = None     # first day to search
    days: int = 1                       # how many consecutive days the request covers
    label: str = ""                     # human-readable description
    flexible: bool = False
    error: Optional[str] = None         # invalid_date | past_date | same_day | too_far

    def to_slot(self) -> dict:
        return {"start": self.start.isoformat(), "days": self.days, "label": self.label, "flexible": self.flexible}


def fmt(d: dt.date) -> str:
    return d.strftime("%a %d %b %Y")


def _validated(d: dt.date, today: dt.date) -> DateResult:
    if d < today:
        return DateResult(error="past_date", label=fmt(d))
    if d == today:
        return DateResult(error="same_day", label=fmt(d))
    if (d - today).days > config.BOOKING_HORIZON_DAYS:
        return DateResult(error="too_far", label=fmt(d))
    return DateResult(start=d, days=1, label=fmt(d))


def _build(year: Optional[int], month: int, day: int, today: dt.date) -> DateResult:
    explicit_year = year is not None
    if year is not None and year < 100:
        year += 2000
    y = year or today.year
    try:
        d = dt.date(y, month, day)
    except ValueError:
        return DateResult(error="invalid_date", label="%02d/%02d" % (day, month))
    if not explicit_year and d < today:          # "5 Jan" said in December means next January
        try:
            d = dt.date(y + 1, month, day)
        except ValueError:
            return DateResult(error="invalid_date")
    return _validated(d, today)


def parse_date(text: str, today: dt.date) -> Optional[DateResult]:
    """Return a DateResult if the text mentions a date preference, else None."""
    t = text.lower()

    m = _ISO.search(t)
    if m:
        return _build(int(m.group(1)), int(m.group(2)), int(m.group(3)), today)
    m = _D_MON.search(t)
    if m:
        return _build(int(m.group(3)) if m.group(3) else None, MONTHS[m.group(2)], int(m.group(1)), today)
    m = _MON_D.search(t)
    if m:
        return _build(int(m.group(3)) if m.group(3) else None, MONTHS[m.group(1)], int(m.group(2)), today)
    m = _DMY.search(t)                            # day/month[/year] - Indian/UK order
    if m:
        return _build(int(m.group(3)) if m.group(3) else None, int(m.group(2)), int(m.group(1)), today)

    if "day after tomorrow" in t:
        return _validated(today + dt.timedelta(days=2), today)
    if re.search(r"\b(tomorrow|tmrw|tomorow|tommorow)\b", t):
        return _validated(today + dt.timedelta(days=1), today)
    if re.search(r"\b(today|tonight|right now)\b", t):
        return _validated(today, today)
    if re.search(r"\b(yesterday|last week|last month)\b", t):
        return DateResult(error="past_date", label="That date")
    m = _IN_DAYS.search(t)
    if m:
        return _validated(today + dt.timedelta(days=int(m.group(1))), today)
    if re.search(r"\bnext week\b", t):
        monday = today + dt.timedelta(days=7 - today.weekday())
        return DateResult(start=monday, days=6, label="next week (from %s)" % fmt(monday), flexible=True)
    if re.search(r"\bthis week\b", t):
        start = today + dt.timedelta(days=1)
        days = max(1, 6 - start.weekday())
        return DateResult(start=start, days=days, label="this week", flexible=True)
    m = _WEEKDAY.search(t)
    if m:
        target = WEEKDAYS[m.group(2)]
        if m.group(1) == "next":                      # "next Friday" = Friday of the following week
            delta = (7 - today.weekday()) + target
        else:                                         # bare / "this" / "coming": next occurrence, never today
            delta = (target - today.weekday()) % 7 or 7
        return _validated(today + dt.timedelta(days=delta), today)
    if _FLEX.search(t):
        start = today + dt.timedelta(days=1)
        return DateResult(start=start, days=config.FLEXIBLE_WINDOW_DAYS, label="earliest available", flexible=True)
    return None


def parse_time_pref(text: str) -> Optional[str]:
    t = text.lower()
    if re.search(r"\b(morning|before noon|before lunch|a\.?m\.?)\b", t):
        return "morning"
    if re.search(r"\b(afternoon|after lunch|post lunch)\b", t):
        return "afternoon"
    if re.search(r"\b(evening|after work|late)\b", t):
        return "evening"
    exact = parse_exact_time(t)
    if exact:
        return bucket(exact)
    return None


def parse_exact_time(text: str) -> Optional[str]:
    """Return 'HH:MM' for inputs such as '10:30', '3 pm', '9:00am'."""
    m = _TIME.search(text.lower())
    if not m:
        return None
    if m.group(1) is not None:
        hour, minute, ampm = int(m.group(1)), int(m.group(2)), m.group(3)
    else:
        hour, minute, ampm = int(m.group(4)), 0, m.group(5)
    if ampm == "pm" and hour < 12:
        hour += 12
    if ampm == "am" and hour == 12:
        hour = 0
    if ampm is None and 1 <= hour <= 7:           # "3:30" at a clinic means the afternoon
        hour += 12
    if hour > 23 or minute > 59:
        return None
    return "%02d:%02d" % (hour, minute)


def bucket(hhmm: str) -> str:
    hour = int(hhmm[:2])
    return "morning" if hour < 12 else ("afternoon" if hour < 17 else "evening")
