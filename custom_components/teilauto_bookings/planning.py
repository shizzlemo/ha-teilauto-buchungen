"""Reine Hilfsfunktionen für den Abgleich Kalender ↔ Buchungen (ohne Home Assistant)."""
from __future__ import annotations

import math
import re
from datetime import date, datetime, time, timedelta, tzinfo
from typing import Any


def normalize_city(name: str | None) -> str:
    """'Halle (Saale)' und 'Halle' sollen gleich behandelt werden."""
    s = re.sub(r"\(.*?\)", "", name or "").lower().replace("ß", "ss")
    s = re.sub(r"[^a-z0-9äöü ]", " ", s)
    return " ".join(s.split())


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(h))


def is_outside(
    home_city: str | None,
    home_pos: tuple[float, float],
    event_city: str | None,
    event_pos: tuple[float | None, float | None],
    min_km: float = 3.0,
) -> bool | None:
    """True, wenn der Ort in einer anderen Stadt liegt; None, wenn das nicht feststellbar ist."""
    if not normalize_city(home_city) or not normalize_city(event_city):
        return None
    if normalize_city(home_city) == normalize_city(event_city):
        return False
    if event_pos[0] is None or event_pos[1] is None:
        return True
    return haversine_km(home_pos, (event_pos[0], event_pos[1])) >= min_km


def covered(
    start: datetime,
    end: datetime,
    bookings: list[tuple[datetime, datetime]],
    buffer: timedelta,
) -> bool:
    """Gibt es eine Buchung, die den Termin (inkl. Puffer für Hin- und Rückfahrt) berührt?"""
    low, high = start - buffer, end + buffer
    return any(b_start < high and b_end > low for b_start, b_end in bookings)


def parse_when(value: Any, tz: tzinfo) -> tuple[datetime, bool] | None:
    """Wandelt einen Kalenderwert in (Zeitpunkt, ganztägig) um.

    Akzeptiert datetime/date-Objekte sowie Text mit 'T' oder Leerzeichen als Trenner.
    Reine Datumswerte sind ganztägig und beginnen um 00:00 Uhr in der Zeitzone `tz`.
    """
    if isinstance(value, datetime):
        return (value if value.tzinfo else value.replace(tzinfo=tz)), False
    if isinstance(value, date):
        return datetime.combine(value, time.min, tzinfo=tz), True
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    try:
        if len(text) <= 10:
            return datetime.combine(date.fromisoformat(text), time.min, tzinfo=tz), True
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return (parsed if parsed.tzinfo else parsed.replace(tzinfo=tz)), False
