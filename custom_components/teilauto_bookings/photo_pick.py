"""Auswahl eines passenden Fotos aus Wikimedia-Commons-Suchergebnissen (ohne Home Assistant)."""
from __future__ import annotations

import unicodedata
from typing import Any
from urllib.parse import urlparse

ALLOWED_HOST = "upload.wikimedia.org"  # alte Adresse; Wikimedia stellt auf thumb.wikimedia.org um


def is_allowed_image_url(url: str | None) -> bool:
    """Nur https-Bilder von Wikimedia-Servern (upload./thumb.wikimedia.org) sind erlaubt."""
    if not url:
        return False
    parsed = urlparse(url)
    host = parsed.hostname or ""
    return parsed.scheme == "https" and (host == "wikimedia.org" or host.endswith(".wikimedia.org"))
_EXCLUDE = (
    "interior", "innenraum", "cockpit", "engine", "motor", "wheel", "felge", "dashboard",
    "detail", "logo", "badge", "emblem", "seat", "sitz", "kofferraum", "trunk", "headlight", "scheinwerfer",
)


def fold(text: str) -> str:
    """Kleinbuchstaben ohne Akzente: 'Mégane' -> 'megane'."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower().replace("_", " ")


def pick_commons_image(pages: list[dict[str, Any]], model: str) -> str | None:
    """Wählt aus Suchtreffern (prop=imageinfo) das Foto, das am besten zum Modellnamen passt."""
    words = [w for w in fold(model).replace("-", " ").split() if w]
    if not words:
        return None
    needed = len(words) if len(words) <= 2 else len(words) - 1
    best: tuple[int, int, str] | None = None
    for page in pages:
        info = (page.get("imageinfo") or [{}])[0]
        url = info.get("thumburl") or info.get("url")
        title = fold(str(page.get("title", "")))
        if info.get("mime") != "image/jpeg" or not url:
            continue
        if not is_allowed_image_url(url):
            continue
        if any(x in title for x in _EXCLUDE):
            continue
        score = sum(1 for w in words if w in title)
        if score < needed:
            continue
        candidate = (-score, int(page.get("index", 99)), url)
        if best is None or candidate < best:
            best = candidate
    return best[2] if best else None
