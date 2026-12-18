"""Optionale Anreicherung: Fahrzeugfoto (Wikipedia) und Koordinaten (Nominatim).

Es werden nur der Modellname bzw. die Stationsadresse übertragen, niemals
Namen, Zeiten oder Mailinhalte.
"""
from __future__ import annotations

import asyncio
import logging
import re

import aiohttp

from .booking_parser import geocode_queries, location_city
from .const import USER_AGENT
from .photo_pick import pick_commons_image, pick_wikipedia_image, title_matches

_LOGGER = logging.getLogger(__name__)
_TIMEOUT = aiohttp.ClientTimeout(total=15)
_HEADERS = {"User-Agent": USER_AGENT}


def _terms(model: str) -> list[str]:
    words = model.split()
    terms = [model]
    if len(words) > 2:
        terms.append(" ".join(words[:2]))
    return terms


def urlparse_host(url: str | None) -> str | None:
    """Hostname einer URL (für die Diagnose); None, wenn kein Bild vorhanden ist."""
    from urllib.parse import urlparse

    return urlparse(url).hostname if url else None


def _wiki_params(term: str) -> dict[str, str]:
    return {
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


def _commons_params(term: str) -> dict[str, str]:
    return {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "generator": "search",
        "gsrnamespace": "6",
        "gsrsearch": f"{term} filetype:bitmap",
        "gsrlimit": "15",
        "prop": "imageinfo",
        "iiprop": "url|mime",
        "iiurlwidth": "960",
    }


async def _wiki_thumbnail(session: aiohttp.ClientSession, lang: str, term: str, model: str) -> str | None:
    params = _wiki_params(term)
    try:
        async with session.get(
            f"https://{lang}.wikipedia.org/w/api.php", params=params, headers=_HEADERS, timeout=_TIMEOUT
        ) as resp:
            if resp.status != 200:
                _LOGGER.warning("Wikipedia-Abfrage für %r (%s) lieferte HTTP %s", term, lang, resp.status)
                return None
            data = await resp.json(content_type=None)
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
        _LOGGER.warning("Wikipedia-Abfrage für %r (%s) fehlgeschlagen: %s", term, lang, err)
        return None
    # Nur Artikel, deren Titel zum Modell passt (sonst käme z. B. ein Renault Kangoo für den Opel Combo).
    return pick_wikipedia_image((data.get("query") or {}).get("pages") or [], model)


async def _commons_thumbnail(session: aiohttp.ClientSession, term: str, model: str) -> str | None:
    """Rückfall: Fotosuche in Wikimedia Commons (viele Fahrzeugfotos pro Modell)."""
    params = _commons_params(term)
    try:
        async with session.get(
            "https://commons.wikimedia.org/w/api.php", params=params, headers=_HEADERS, timeout=_TIMEOUT
        ) as resp:
            if resp.status != 200:
                _LOGGER.warning("Commons-Abfrage für %r lieferte HTTP %s", term, resp.status)
                return None
            data = await resp.json(content_type=None)
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
        _LOGGER.warning("Commons-Abfrage für %r fehlgeschlagen: %s", term, err)
        return None
    return pick_commons_image((data.get("query") or {}).get("pages") or [], model)


async def fetch_photo(session: aiohttp.ClientSession, model: str) -> str | None:
    """Sucht ein Modellfoto (Wikipedia, dann Commons); nur upload.wikimedia.org wird akzeptiert."""
    for lang in ("de", "en"):
        for term in _terms(model):
            url = await _wiki_thumbnail(session, lang, term, model)
            if url:
                _LOGGER.debug("Foto für %r aus Wikipedia (%s)", model, lang)
                return url
    for term in _terms(model):
        url = await _commons_thumbnail(session, term, model)
        if url:
            _LOGGER.debug("Foto für %r aus Wikimedia Commons", model)
            return url
    return None


async def fetch_coordinates(session: aiohttp.ClientSession, location: str) -> tuple[float, float] | None:
    """Wandelt eine Stationsadresse über Nominatim (OpenStreetMap) in Koordinaten um.

    Treffer, deren Anschrift nicht die angegebene Stadt enthält, werden verworfen.
    """
    hint = re.sub(r"\(.*?\)", "", location_city(location)).strip().lower()
    for index, query in enumerate(geocode_queries(location)):
        if index:
            await asyncio.sleep(1.1)  # Nominatim: höchstens 1 Anfrage pro Sekunde
        params = {"q": query, "format": "jsonv2", "limit": "3", "countrycodes": "de"}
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
        for item in data or []:
            if hint and hint not in str(item.get("display_name", "")).lower():
                continue  # Treffer in einer anderen Stadt
            try:
                return float(item["lat"]), float(item["lon"])
            except (KeyError, TypeError, ValueError):
                continue
    return None


MAX_IMAGE_BYTES = 5_000_000


async def download_image(session: aiohttp.ClientSession, url: str) -> tuple[bytes, str] | None:
    """Lädt ein Bild herunter (https, nur image/*, höchstens 5 MB)."""
    if not url.startswith("https://"):
        return None
    try:
        async with session.get(url, headers=_HEADERS, timeout=aiohttp.ClientTimeout(total=20)) as resp:
            if resp.status != 200:
                _LOGGER.warning("Fahrzeugfoto konnte nicht geladen werden (HTTP %s): %s", resp.status, url)
                return None
            ctype = resp.headers.get("Content-Type", "").split(";")[0].strip()
            if not ctype.startswith("image/"):
                _LOGGER.warning("Fahrzeugfoto hat unerwarteten Typ %r: %s", ctype, url)
                return None
            chunks: list[bytes] = []
            size = 0
            async for chunk in resp.content.iter_chunked(65536):
                size += len(chunk)
                if size > MAX_IMAGE_BYTES:
                    _LOGGER.warning("Fahrzeugfoto ist zu groß: %s", url)
                    return None
                chunks.append(chunk)
            return b"".join(chunks), ctype
    except (aiohttp.ClientError, TimeoutError) as err:
        _LOGGER.warning("Fahrzeugfoto konnte nicht geladen werden (%s): %s", err, url)
        return None


def _place_from(item: dict) -> dict | None:
    try:
        addr = item.get("address") or {}
        city = addr.get("city") or addr.get("town") or addr.get("village") or addr.get("municipality") or addr.get("county")
        return {"lat": float(item["lat"]), "lon": float(item["lon"]), "city": city}
    except (KeyError, TypeError, ValueError):
        return None


async def _nominatim(session: aiohttp.ClientSession, path: str, params: dict) -> dict | list | None:
    try:
        async with session.get(
            f"https://nominatim.openstreetmap.org/{path}", params=params, headers=_HEADERS, timeout=_TIMEOUT
        ) as resp:
            if resp.status != 200:
                return None
            return await resp.json(content_type=None)
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
        _LOGGER.debug("Nominatim-Abfrage fehlgeschlagen: %s", err)
        return None


async def geocode_place(session: aiohttp.ClientSession, query: str) -> dict | None:
    """Adresse -> {lat, lon, city} (weltweit)."""
    data = await _nominatim(session, "search", {"q": query, "format": "jsonv2", "limit": "1", "addressdetails": "1"})
    return _place_from(data[0]) if isinstance(data, list) and data else None


async def reverse_city(session: aiohttp.ClientSession, lat: float, lon: float) -> str | None:
    """Koordinaten -> Stadtname."""
    data = await _nominatim(
        session, "reverse", {"lat": str(lat), "lon": str(lon), "format": "jsonv2", "zoom": "10", "addressdetails": "1"}
    )
    place = _place_from(data) if isinstance(data, dict) and "lat" in data else None
    return place["city"] if place else None


async def diagnose_photo(session: aiohttp.ClientSession, model: str) -> dict:
    """Prüft die Fotosuche Schritt für Schritt (Dienst 'test_photo')."""
    report: dict = {"model": model, "schritte": []}

    async def get_json(url: str, params: dict[str, str]) -> tuple[object, dict | None]:
        try:
            async with session.get(url, params=params, headers=_HEADERS, timeout=_TIMEOUT) as resp:
                if resp.status != 200:
                    return resp.status, None
                return resp.status, await resp.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
            return f"Fehler: {err}", None

    picked: str | None = None
    for lang in ("de", "en"):
        status, data = await get_json(f"https://{lang}.wikipedia.org/w/api.php", _wiki_params(model))
        pages = sorted(((data or {}).get("query") or {}).get("pages") or [], key=lambda p: p.get("index", 99))
        report["schritte"].append(
            {
                "quelle": f"wikipedia_{lang}",
                "http": status,
                "treffer": [
                    {
                        "titel": p.get("title"),
                        "bild_host": urlparse_host((p.get("thumbnail") or {}).get("source")),
                        "titel_passt": title_matches(str(p.get("title", "")), model),
                    }
                    for p in pages[:5]
                ],
            }
        )
        picked = picked or pick_wikipedia_image(pages, model)
    status, data = await get_json("https://commons.wikimedia.org/w/api.php", _commons_params(model))
    pages = sorted(((data or {}).get("query") or {}).get("pages") or [], key=lambda p: p.get("index", 99))
    commons = pick_commons_image(pages, model)
    report["schritte"].append(
        {"quelle": "commons", "http": status, "treffer": [p.get("title") for p in pages[:8]], "gewaehlt": commons}
    )
    picked = picked or commons
    report["gewaehltes_bild"] = picked
    if picked:
        try:
            async with session.get(picked, headers=_HEADERS, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                body = await resp.content.read(65536)
                report["download"] = {
                    "http": resp.status,
                    "content_type": resp.headers.get("Content-Type"),
                    "erste_bytes": len(body),
                }
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            report["download"] = {"fehler": str(err)}
    return report
