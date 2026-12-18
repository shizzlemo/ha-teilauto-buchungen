"""Auswahl passender Fahrzeugfotos aus Wikimedia-Suchergebnissen (ohne Home Assistant)."""
from __future__ import annotations

import re
import unicodedata
from typing import Any
from urllib.parse import urlparse

_EXCLUDE = (
    "interior", "innenraum", "cockpit", "engine", "motor", "wheel", "felge", "dashboard",
    "detail", "logo", "badge", "emblem", "seat", "sitz", "kofferraum", "trunk", "headlight", "scheinwerfer",
)
_ALIASES = {
    "vw": {"vw", "volkswagen"},
    "volkswagen": {"vw", "volkswagen"},
    "mercedes": {"mercedes", "benz", "mb"},
    "benz": {"mercedes", "benz", "mb"},
    "mb": {"mercedes", "benz", "mb"},
}


def is_allowed_image_url(url: str | None) -> bool:
    """Nur https-Bilder von Wikimedia-Servern (upload./thumb.wikimedia.org) sind erlaubt."""
    if not url:
        return False
    parsed = urlparse(url)
    host = parsed.hostname or ""
    return parsed.scheme == "https" and (host == "wikimedia.org" or host.endswith(".wikimedia.org"))


def fold(text: str) -> str:
    """Kleinbuchstaben ohne Akzente: 'Mégane' -> 'megane'."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower().replace("_", " ")


def tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", fold(text))


def title_score(title: str, model: str) -> tuple[int, int]:
    """(Zahl der passenden Modellwörter im Titel, nötige Zahl). Marke und Modell müssen im Titel stehen."""
    words = tokens(model)
    have = set(tokens(title))
    score = sum(1 for w in words if have & _ALIASES.get(w, {w}))
    needed = len(words) if len(words) <= 2 else len(words) - 1
    return score, needed


def title_matches(title: str, model: str) -> bool:
    score, needed = title_score(title, model)
    return bool(tokens(model)) and score >= needed


def pick_wikipedia_image(pages: list[dict[str, Any]], model: str) -> str | None:
    """Wählt das Vorschaubild des Wikipedia-Artikels, dessen Titel am besten zum Modell passt."""
    best: tuple[int, int, str] | None = None
    for page in pages:
        url = (page.get("thumbnail") or {}).get("source")
        if not is_allowed_image_url(url) or not title_matches(str(page.get("title", "")), model):
            continue
        candidate = (-title_score(str(page.get("title", "")), model)[0], int(page.get("index", 99)), url)
        if best is None or candidate < best:
            best = candidate
    return best[2] if best else None


def pick_commons_image(pages: list[dict[str, Any]], model: str) -> str | None:
    """Wählt aus Commons-Treffern (prop=imageinfo) das Foto, das am besten zum Modellnamen passt."""
    best: tuple[int, int, str] | None = None
    for page in pages:
        info = (page.get("imageinfo") or [{}])[0]
        url = info.get("thumburl") or info.get("url")
        title = str(page.get("title", ""))
        if info.get("mime") != "image/jpeg" or not is_allowed_image_url(url):
            continue
        if any(x in fold(title) for x in _EXCLUDE) or not title_matches(title, model):
            continue
        candidate = (-title_score(title, model)[0], int(page.get("index", 99)), url)
        if best is None or candidate < best:
            best = candidate
    return best[2] if best else None
