"""Optionale Anreicherung: Fahrzeugfoto (Wikipedia) und Koordinaten (Nominatim).

Es werden nur der Modellname bzw. die Stationsadresse übertragen, niemals
Namen, Zeiten oder Mailinhalte.
"""
from __future__ import annotations

import asyncio
import logging
from urllib.parse import urlparse

import aiohttp

from .booking_parser import geocode_queries
from .const import USER_AGENT

_LOGGER = logging.getLogger(__name__)
_TIMEOUT = aiohttp.ClientTimeout(total=15)
_HEADERS = {"User-Agent": USER_AGENT}
_ALLOWED_IMAGE_HOST = "upload.wikimedia.org"


def _terms(model: str) -> list[str]:
    words = model.split()
    terms = [model]
    if len(words) > 2:
        terms.append(" ".join(words[:2]))
    return terms


async def _wiki_thumbnail(session: aiohttp.ClientSession, lang: str, term: str) -> str | None:
    params = {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "generator": "search",
        "gsrsearch": term,
        "gsrnamespace": "0",
        "gsrlimit": "5",
        "prop": "pageimages",
        "piprop": "thumbnail",
        "pithumbsize": "960",  # Standardgröße; Wikimedia lehnt andere Breiten teils ab
    }
    try:
        async with session.get(
            f"https://{lang}.wikipedia.org/w/api.php", params=params, headers=_HEADERS, timeout=_TIMEOUT
        ) as resp:
            if resp.status != 200:
                return None
            data = await resp.json(content_type=None)
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
        _LOGGER.debug("Wikipedia-Abfrage fehlgeschlagen: %s", err)
        return None
    pages = (data.get("query") or {}).get("pages") or []
    for page in sorted(pages, key=lambda p: p.get("index", 99)):
        url = (page.get("thumbnail") or {}).get("source")
        if url:
            parsed = urlparse(url)
            if parsed.scheme == "https" and parsed.hostname == _ALLOWED_IMAGE_HOST:
                return url
    return None


async def fetch_photo(session: aiohttp.ClientSession, model: str) -> str | None:
    """Sucht ein Modellfoto; nur Bilder von upload.wikimedia.org werden akzeptiert."""
    for lang in ("de", "en"):
        for term in _terms(model):
            url = await _wiki_thumbnail(session, lang, term)
            if url:
                return url
    return None


async def fetch_coordinates(session: aiohttp.ClientSession, location: str) -> tuple[float, float] | None:
    """Wandelt eine Stationsadresse über Nominatim (OpenStreetMap) in Koordinaten um."""
    for index, query in enumerate(geocode_queries(location)):
        if index:
            await asyncio.sleep(1.1)  # Nominatim: höchstens 1 Anfrage pro Sekunde
        params = {"q": query, "format": "jsonv2", "limit": "1", "countrycodes": "de"}
        try:
            async with session.get(
                "https://nominatim.openstreetmap.org/search", params=params, headers=_HEADERS, timeout=_TIMEOUT
            ) as resp:
                if resp.status != 200:
                    continue
                data = await resp.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
            _LOGGER.debug("Nominatim-Abfrage fehlgeschlagen: %s", err)
            continue
        if data:
            try:
                return float(data[0]["lat"]), float(data[0]["lon"])
            except (KeyError, TypeError, ValueError):
                continue
    return None
