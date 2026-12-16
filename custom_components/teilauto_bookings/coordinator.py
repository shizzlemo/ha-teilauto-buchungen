"""Koordinator: holt Mails, spielt Buchungen ab und reichert sie an."""
from __future__ import annotations

import asyncio
import imaplib
import logging
import time
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .booking_parser import parse_coordinates, parse_email, parse_overrides, replay
from .const import (
    CONF_FOLDER,
    CONF_GEOCODE,
    CONF_HISTORY_DAYS,
    CONF_PHOTO_OVERRIDES,
    CONF_PHOTOS,
    CONF_SCAN_INTERVAL,
    CONF_STATIONS,
    CONF_STRICT_AUTH,
    DEFAULT_HISTORY_DAYS,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_ENRICHED_BOOKINGS,
    NEGATIVE_CACHE_SECONDS,
    PARSER_VERSION,
    STORE_VERSION,
)
from .enrich import fetch_coordinates, fetch_photo
from .imap_client import ImapAuthError, ImapConnectError, fetch_new_messages

_LOGGER = logging.getLogger(__name__)

type TeilautoConfigEntry = ConfigEntry[TeilautoCoordinator]


class TeilautoCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Liest teilAuto-Mails und stellt die kommenden Buchungen bereit."""

    config_entry: TeilautoConfigEntry

    def __init__(self, hass: HomeAssistant, entry: TeilautoConfigEntry) -> None:
        minutes = int(entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(minutes=max(5, minutes)),
        )
        self._store: Store[dict[str, Any]] = Store(hass, STORE_VERSION, f"{DOMAIN}.{entry.entry_id}")
        self._state: dict[str, Any] | None = None
        self._mails_found = 0
        self._dirty = False
        self._session = async_get_clientsession(hass)
        self._last_geocode = 0.0

    # ------------------------------------------------------------------ Helfer
    def _opt(self, key: str, default: Any) -> Any:
        return self.config_entry.options.get(key, default)

    async def _load(self) -> None:
        stored = await self._store.async_load() or {}
        events = stored.get("events", {}) if stored.get("parser_version") == PARSER_VERSION else {}
        self._state = {
            "validity": stored.get("validity"),
            "events": events,
            "photos": stored.get("photos_v2", {}),  # v2: Bild-URLs mit Standardgröße
            "geo": stored.get("geo", {}),
        }

    @staticmethod
    def _aware(value: str) -> datetime:
        return datetime.fromisoformat(value).replace(tzinfo=dt_util.DEFAULT_TIME_ZONE)

    def _parse_all(self, raws: dict[str, bytes], strict: bool) -> dict[str, dict[str, Any]]:
        seen = dt_util.utcnow().isoformat()
        parsed: dict[str, dict[str, Any]] = {}
        for key, raw in raws.items():
            reasons: list[str] = []
            event = parse_email(raw, strict=strict, reject=reasons)
            # Nicht auswertbare Mails werden vermerkt, damit sie nicht erneut geladen werden.
            parsed[key] = event or {"kind": None, "mail_date": seen, "reason": reasons[0] if reasons else "unknown"}
        return parsed

    def _prune(self, history_days: int) -> None:
        assert self._state is not None
        cutoff = (dt_util.utcnow() - timedelta(days=history_days)).isoformat()
        past = (datetime.now() - timedelta(days=14)).isoformat()
        for key, ev in list(self._state["events"].items()):
            if ev.get("mail_date", "") >= cutoff:
                continue  # noch im Suchfenster: behalten, sonst würde die Mail neu geladen
            latest = max(ev.get("start") or "", ev.get("old_start") or "")
            if ev.get("kind") is None or latest < past:
                del self._state["events"][key]
                self._dirty = True

    # ------------------------------------------------------------ Anreicherung
    async def _photo_for(self, model: str) -> str | None:
        assert self._state is not None
        low = model.lower()
        for key, url in parse_overrides(self._opt(CONF_PHOTO_OVERRIDES, "")).items():
            if key in low:
                return url if url.startswith(("https://", "/")) else None
        if not self._opt(CONF_PHOTOS, True) or not model:
            return None
        hit = self._state["photos"].get(model)
        if hit and (hit.get("url") or time.time() - hit.get("ts", 0) < NEGATIVE_CACHE_SECONDS):
            return hit.get("url")
        url = await fetch_photo(self._session, model)
        self._state["photos"][model] = {"url": url, "ts": time.time()}
        self._dirty = True
        return url

    async def _coords_for(self, location: str) -> tuple[float, float] | None:
        assert self._state is not None
        low = location.lower()
        for key, value in parse_overrides(self._opt(CONF_STATIONS, "")).items():
            if key in low:
                return parse_coordinates(value)
        if not self._opt(CONF_GEOCODE, True) or not location:
            return None
        hit = self._state["geo"].get(location)
        if hit and (hit.get("lat") is not None or time.time() - hit.get("ts", 0) < NEGATIVE_CACHE_SECONDS):
            return (hit["lat"], hit["lon"]) if hit.get("lat") is not None else None
        wait = 1.1 - (time.time() - self._last_geocode)
        if wait > 0:
            await asyncio.sleep(wait)
        coords = await fetch_coordinates(self._session, location)
        self._last_geocode = time.time()
        self._state["geo"][location] = {
            "lat": coords[0] if coords else None,
            "lon": coords[1] if coords else None,
            "ts": time.time(),
        }
        self._dirty = True
        return coords

    # --------------------------------------------------------------- Aktualisierung
    async def _async_update_data(self) -> dict[str, Any]:
        if self._state is None:
            await self._load()
        assert self._state is not None
        state = self._state
        data = self.config_entry.data
        history = int(self._opt(CONF_HISTORY_DAYS, DEFAULT_HISTORY_DAYS))
        strict = bool(self._opt(CONF_STRICT_AUTH, True))

        if not strict:
            # Wegen DKIM verworfene Mails erneut prüfen, nachdem die Option abgeschaltet wurde.
            for key, ev in list(state["events"].items()):
                if ev.get("reason") == "dkim":
                    del state["events"][key]
                    self._dirty = True

        try:
            validity, raws, found = await self.hass.async_add_executor_job(
                fetch_new_messages,
                data[CONF_HOST],
                data[CONF_PORT],
                data[CONF_USERNAME],
                data[CONF_PASSWORD],
                data[CONF_FOLDER],
                history,
                set(state["events"]),
            )
        except ImapAuthError as err:
            raise ConfigEntryAuthFailed("Anmeldung am Mailserver fehlgeschlagen") from err
        except (ImapConnectError, imaplib.IMAP4.error, OSError, TimeoutError) as err:
            raise UpdateFailed(f"Mailserver nicht erreichbar: {err}") from err

        if validity and validity != state.get("validity"):
            prefix = f"{validity}:"
            state["events"] = {k: v for k, v in state["events"].items() if k.startswith(prefix)}
            state["validity"] = validity
            self._dirty = True

        if raws:
            parsed = await self.hass.async_add_executor_job(self._parse_all, raws, strict)
            state["events"].update(parsed)
            self._dirty = True
            rejected: dict[str, int] = {}
            for ev in parsed.values():
                if not ev.get("kind"):
                    rejected[ev["reason"]] = rejected.get(ev["reason"], 0) + 1
            _LOGGER.info(
                "%s Mails von teilAuto gefunden, %s neu geprüft: %s als Buchungsmail erkannt, abgelehnt: %s",
                found,
                len(raws),
                len(parsed) - sum(rejected.values()),
                rejected or "keine",
            )
        else:
            _LOGGER.debug("%s Mails von teilAuto gefunden, keine neuen", found)

        self._mails_found = found
        self._prune(history)

        active = replay([e for e in state["events"].values() if e.get("kind")])
        now = dt_util.now()
        bookings: list[dict[str, Any]] = []
        for ev in active.values():
            start = self._aware(ev["start"])
            end = self._aware(ev["end"]) if ev.get("end") else start + timedelta(hours=24)
            if end < now:
                continue
            bookings.append(
                {
                    "start": start,
                    "end": end,
                    "vehicle": ev["vehicle"],
                    "model": ev["model"],
                    "plate": ev["plate"],
                    "location": ev["location"],
                    "remark": ev["remark"],
                    "photo": None,
                    "latitude": None,
                    "longitude": None,
                }
            )
        bookings.sort(key=lambda b: b["start"])

        for booking in bookings[:MAX_ENRICHED_BOOKINGS]:
            booking["photo"] = await self._photo_for(booking["model"])
            coords = await self._coords_for(booking["location"])
            if coords:
                booking["latitude"], booking["longitude"] = coords

        if self._dirty:
            await self._store.async_save(
                {
                    "validity": state["validity"],
                    "events": state["events"],
                    "photos_v2": state["photos"],
                    "geo": state["geo"],
                    "parser_version": PARSER_VERSION,
                }
            )
            self._dirty = False

        stats: dict[str, Any] = {"mails_found": self._mails_found, "mails_stored": len(state["events"])}
        for ev in state["events"].values():
            label = ev.get("kind") or f"rejected_{ev.get('reason', 'unknown')}"
            stats[label] = stats.get(label, 0) + 1

        return {"bookings": bookings, "next": bookings[0] if bookings else None, "stats": stats}

    async def async_remove_store(self) -> None:
        await self._store.async_remove()
