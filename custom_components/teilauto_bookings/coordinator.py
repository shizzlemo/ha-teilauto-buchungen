"""Koordinator: holt Mails, spielt Buchungen ab, reichert sie an und prüft den Kalender."""
from __future__ import annotations

import asyncio
import hashlib
import imaplib
import logging
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .booking_parser import parse_coordinates, parse_email, parse_overrides, replay
from .const import (
    CONF_BUFFER_HOURS,
    CONF_CALENDARS,
    CONF_FOLDER,
    CONF_GEOCODE,
    CONF_HISTORY_DAYS,
    CONF_HOME_CITY,
    CONF_LOOKAHEAD_DAYS,
    CONF_NOTIFY_SERVICES,
    CONF_PHOTO_OVERRIDES,
    CONF_PHOTOS,
    CONF_SCAN_INTERVAL,
    CONF_STATIONS,
    CONF_STRICT_AUTH,
    DEFAULT_BUFFER_HOURS,
    DEFAULT_HISTORY_DAYS,
    DEFAULT_LOOKAHEAD_DAYS,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    EVENT_MISSING,
    MAX_ENRICHED_BOOKINGS,
    MAX_EVENT_GEOCODES_PER_POLL,
    MIN_OUTSIDE_KM,
    NEGATIVE_CACHE_SECONDS,
    PARSER_VERSION,
    PHOTO_NEGATIVE_CACHE_SECONDS,
    PHOTO_URL_BASE,
    STORE_VERSION,
)
from .enrich import download_image, fetch_coordinates, fetch_photo, geocode_place, reverse_city
from .imap_client import ImapAuthError, ImapConnectError, fetch_new_messages
from .planning import covered, is_outside, parse_when

_LOGGER = logging.getLogger(__name__)
_EXTENSIONS = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/gif": "gif"}
_WEEKDAYS = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")

type TeilautoConfigEntry = ConfigEntry[TeilautoCoordinator]


def photo_dir(hass: HomeAssistant) -> Path:
    """Ordner mit den zwischengespeicherten Fahrzeugfotos."""
    return Path(hass.config.path(".storage", "teilauto_bookings", "photos"))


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
        self._dirty = False
        self._mails_found = 0
        self._session = async_get_clientsession(hass)
        self._last_nominatim = 0.0

    # ------------------------------------------------------------------ Helfer
    def _opt(self, key: str, default: Any) -> Any:
        return self.config_entry.options.get(key, default)

    def _german(self) -> bool:
        return (self.hass.config.language or "de").startswith("de")

    async def _load(self) -> None:
        stored = await self._store.async_load() or {}
        events = stored.get("events", {}) if stored.get("parser_version") == PARSER_VERSION else {}
        self._state = {
            "validity": stored.get("validity"),
            "events": events,
            "photos": stored.get("photos_v3", {}),  # v3: verwirft alte Fehlversuche
            "files": stored.get("files", {}),
            "geo": stored.get("geo", {}),
            "geo_events": stored.get("geo_events", {}),
            "home": stored.get("home"),
            "notified": stored.get("notified", {}),
            "pushed": stored.get("pushed", {}),
        }

    async def _save(self) -> None:
        assert self._state is not None
        st = self._state
        await self._store.async_save(
            {
                "validity": st["validity"],
                "events": st["events"],
                "photos_v3": st["photos"],
                "files": st["files"],
                "geo": st["geo"],
                "geo_events": st["geo_events"],
                "home": st["home"],
                "notified": st["notified"],
                "pushed": st["pushed"],
                "parser_version": PARSER_VERSION,
            }
        )
        self._dirty = False

    @staticmethod
    def _aware(value: str) -> datetime:
        return datetime.fromisoformat(value).replace(tzinfo=dt_util.DEFAULT_TIME_ZONE)

    async def _nominatim_wait(self) -> None:
        """Nominatim erlaubt höchstens eine Anfrage pro Sekunde."""
        wait = 1.1 - (time.time() - self._last_nominatim)
        if wait > 0:
            await asyncio.sleep(wait)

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
    def _write_photo(self, name: str, data: bytes) -> None:
        folder = photo_dir(self.hass)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(data)

    async def _localize(self, url: str) -> str:
        """Speichert ein Wikipedia-Foto lokal und gibt eine Home-Assistant-URL zurück."""
        assert self._state is not None
        if not url.startswith("https://"):
            return url  # eigene Fotos (/local/…) bleiben unverändert
        files = self._state["files"]
        name = files.get(url)
        if name and await self.hass.async_add_executor_job((photo_dir(self.hass) / name).is_file):
            return f"{PHOTO_URL_BASE}/{name}"
        got = await download_image(self._session, url)
        if not got:
            return url  # Notlösung: Browser lädt direkt
        data, ctype = got
        ext = _EXTENSIONS.get(ctype)
        if not ext:
            return url
        name = f"{hashlib.sha1(url.encode()).hexdigest()[:20]}.{ext}"
        await self.hass.async_add_executor_job(self._write_photo, name, data)
        files[url] = name
        self._dirty = True
        return f"{PHOTO_URL_BASE}/{name}"

    async def _photo_for(self, model: str) -> str | None:
        assert self._state is not None
        low = model.lower()
        for key, url in parse_overrides(self._opt(CONF_PHOTO_OVERRIDES, "")).items():
            if key in low:
                return await self._localize(url) if url.startswith(("https://", "/")) else None
        if not self._opt(CONF_PHOTOS, True) or not model:
            return None
        hit = self._state["photos"].get(model)
        if hit and (hit.get("url") or time.time() - hit.get("ts", 0) < PHOTO_NEGATIVE_CACHE_SECONDS):
            url = hit.get("url")
        else:
            url = await fetch_photo(self._session, model)
            _LOGGER.info("Fahrzeugfoto für %r: %s", model, url or "kein Treffer bei Wikipedia")
            self._state["photos"][model] = {"url": url, "ts": time.time()}
            self._dirty = True
        return await self._localize(url) if url else None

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
        await self._nominatim_wait()
        coords = await fetch_coordinates(self._session, location)
        self._last_nominatim = time.time()
        self._state["geo"][location] = {
            "lat": coords[0] if coords else None,
            "lon": coords[1] if coords else None,
            "ts": time.time(),
        }
        self._dirty = True
        return coords

    # ------------------------------------------------------------ Kalenderabgleich
    async def _home_city(self) -> str | None:
        assert self._state is not None
        override = str(self._opt(CONF_HOME_CITY, "")).strip()
        if override:
            return override
        lat, lon = self.hass.config.latitude, self.hass.config.longitude
        key = f"{round(lat, 3)},{round(lon, 3)}"
        hit = self._state.get("home")
        if hit and hit.get("key") == key and (hit.get("city") or time.time() - hit.get("ts", 0) < NEGATIVE_CACHE_SECONDS):
            return hit.get("city")
        await self._nominatim_wait()
        city = await reverse_city(self._session, lat, lon)
        self._last_nominatim = time.time()
        self._state["home"] = {"key": key, "city": city, "ts": time.time()}
        self._dirty = True
        return city

    async def _event_place(self, location: str, lookups_left: list[int]) -> dict[str, Any] | None:
        assert self._state is not None
        cache = self._state["geo_events"]
        hit = cache.get(location)
        if hit and (hit.get("lat") is not None or time.time() - hit.get("ts", 0) < NEGATIVE_CACHE_SECONDS):
            return hit if hit.get("lat") is not None else None
        if lookups_left[0] <= 0:
            return None  # beim nächsten Abruf weiter
        lookups_left[0] -= 1
        await self._nominatim_wait()
        place = await geocode_place(self._session, location)
        self._last_nominatim = time.time()
        cache[location] = {**(place or {"lat": None, "lon": None, "city": None}), "ts": time.time()}
        self._dirty = True
        return place

    async def _check_calendar(self, bookings: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """Findet Termine außerhalb der Heimatstadt, für die keine Buchung existiert.

        Gibt (fehlende Buchungen, Prüfbericht) zurück. Der Bericht erklärt pro Termin die Entscheidung.
        """
        assert self._state is not None
        calendars = list(self._opt(CONF_CALENDARS, []) or [])
        if not calendars:
            return [], {"status": "kein Kalender ausgewählt"}
        home_city = await self._home_city()
        if not home_city:
            _LOGGER.warning("Heimatstadt konnte nicht bestimmt werden, Kalenderabgleich pausiert (Option 'Heimatstadt' setzen)")
            return [], {"status": "Heimatstadt nicht bestimmbar (Option 'Heimatstadt' setzen)"}
        now = dt_util.now()
        days = int(self._opt(CONF_LOOKAHEAD_DAYS, DEFAULT_LOOKAHEAD_DAYS))
        buffer = timedelta(hours=float(self._opt(CONF_BUFFER_HOURS, DEFAULT_BUFFER_HOURS)))
        report: dict[str, Any] = {
            "heimatstadt": home_city,
            "kalender": calendars,
            "zeitraum_bis": (now + timedelta(days=days)).isoformat(),
            "termine_gelesen": 0,
            "ohne_ort": 0,
            "ort_nicht_aufgeloest": 0,
            "gleiche_stadt": 0,
            "gebucht": 0,
            "ohne_buchung": 0,
            "details": [],
        }
        try:
            response = await self.hass.services.async_call(
                "calendar",
                "get_events",
                {"entity_id": calendars, "start_date_time": now, "end_date_time": now + timedelta(days=days)},
                blocking=True,
                return_response=True,
            )
        except (HomeAssistantError, vol.Invalid) as err:
            _LOGGER.warning("Kalendertermine konnten nicht gelesen werden: %s", err)
            report["fehler"] = str(err)
            return [], report

        home_pos = (self.hass.config.latitude, self.hass.config.longitude)
        spans = [(b["start"], b["end"]) for b in bookings]
        report["buchungen_beruecksichtigt"] = [f"{b['start']:%d.%m. %H:%M}–{b['end']:%d.%m. %H:%M} {b['vehicle']}" for b in bookings]
        lookups_left = [MAX_EVENT_GEOCODES_PER_POLL]
        missing: list[dict[str, Any]] = []
        seen: set[str] = set()
        tz = dt_util.DEFAULT_TIME_ZONE

        def note(ev_summary: str, start: datetime | None, location: str, city: str | None, result: str) -> None:
            if len(report["details"]) < 25:
                report["details"].append(
                    {"termin": ev_summary, "beginn": start.isoformat() if start else None, "ort": location, "stadt": city, "ergebnis": result}
                )

        for calendar_id, payload in (response or {}).items():
            for ev in (payload or {}).get("events", []):
                report["termine_gelesen"] += 1
                summary = str(ev.get("summary") or "")
                location = ", ".join(p.strip() for p in str(ev.get("location") or "").splitlines() if p.strip())
                begin = parse_when(ev.get("start"), tz)
                if begin is None:
                    note(summary, None, location, None, "Beginn nicht lesbar")
                    continue
                start, all_day = begin
                finish = parse_when(ev.get("end"), tz)
                end = finish[0] if finish else start + (timedelta(days=1) if all_day else timedelta(hours=1))
                if not location:
                    report["ohne_ort"] += 1
                    note(summary, start, "", None, "kein Ort angegeben")
                    continue
                if end < now:
                    continue
                key = f"{summary}|{start.isoformat()}|{location}"
                if key in seen:
                    continue
                seen.add(key)
                place = await self._event_place(location, lookups_left)
                if not place:
                    report["ort_nicht_aufgeloest"] += 1
                    note(summary, start, location, None, "Ort nicht aufgelöst (wird erneut versucht)")
                    continue
                outside = is_outside(home_city, home_pos, place.get("city"), (place.get("lat"), place.get("lon")), MIN_OUTSIDE_KM)
                if outside is None:
                    report["ort_nicht_aufgeloest"] += 1
                    note(summary, start, location, place.get("city"), "Stadt des Ortes unbekannt")
                    continue
                if not outside:
                    report["gleiche_stadt"] += 1
                    note(summary, start, location, place.get("city"), "gleiche Stadt wie Heimat")
                    continue
                if covered(start, end, spans, buffer):
                    report["gebucht"] += 1
                    note(summary, start, location, place.get("city"), "gebucht (Buchung im Zeitraum inkl. Puffer)")
                    continue
                report["ohne_buchung"] += 1
                note(summary, start, location, place.get("city"), "ohne Buchung: Meldung")
                missing.append(
                    {
                        "key": key,
                        "summary": summary,
                        "start": start.isoformat(),
                        "end": end.isoformat(),
                        "all_day": all_day,
                        "location": location,
                        "city": place.get("city"),
                        "calendar": calendar_id,
                    }
                )
        missing.sort(key=lambda m: m["start"])
        await self._notify(missing, now)
        _LOGGER.debug("Kalenderabgleich: %s", {k: v for k, v in report.items() if k != "details"})
        return [{k: v for k, v in m.items() if k != "key"} for m in missing], report

    def _notify_services(self) -> list[str]:
        """Gewählte Benachrichtigungsdienste (Liste aus dem Dropdown oder alter kommagetrennter Text)."""
        raw = self._opt(CONF_NOTIFY_SERVICES, [])
        if isinstance(raw, str):
            raw = raw.replace("\n", ",").split(",")
        return [str(s).strip().removeprefix("notify.") for s in raw or [] if str(s).strip()]

    async def _notify(self, missing: list[dict[str, Any]], now: datetime) -> None:
        """Meldet jeden betroffenen Termin in Home Assistant einmal; Push pro Gerät, bis er dort angekommen ist."""
        assert self._state is not None
        notified: dict[str, str] = self._state["notified"]
        pushed: dict[str, list[str]] = self._state.setdefault("pushed", {})
        current = {m["key"] for m in missing}
        for key in list(notified):
            if key not in current:  # inzwischen gebucht, gelöscht oder vorbei
                persistent_notification.async_dismiss(self.hass, f"{DOMAIN}_{hashlib.sha1(key.encode()).hexdigest()[:12]}")
                del notified[key]
                self._dirty = True
        for key in list(pushed):
            if key not in current:
                del pushed[key]
                self._dirty = True
        de = self._german()
        services = self._notify_services()
        title = "teilAuto: Termin ohne Buchung" if de else "teilAuto: appointment without booking"
        texts: dict[str, tuple[str, str]] = {}
        for m in missing:
            start = datetime.fromisoformat(m["start"]).astimezone(dt_util.DEFAULT_TIME_ZONE)
            when = f"{_WEEKDAYS[start.weekday()]}, {start:%d.%m.}" + ("" if m.get("all_day") else f" {start:%H:%M}")
            place = m["city"] or m["location"]
            if de:
                message = f"Für „{m['summary']}“ ({when}, {place}) gibt es noch keine teilAuto-Buchung."
            else:
                message = f"There is no teilAuto booking yet for “{m['summary']}” ({when}, {place})."
            texts[m["key"]] = (when, message)
            if m["key"] in notified:
                continue
            notified[m["key"]] = m["end"]
            self._dirty = True
            persistent_notification.async_create(
                self.hass, message, title=title, notification_id=f"{DOMAIN}_{hashlib.sha1(m['key'].encode()).hexdigest()[:12]}"
            )
            self.hass.bus.async_fire(EVENT_MISSING, {k: v for k, v in m.items() if k != "key"})
        # Push: pro Dienst alle Termine, die dort noch nicht angekommen sind (auch nach späterem Hinzufügen des Geräts)
        for service in services:
            todo = [m for m in missing if service not in pushed.get(m["key"], [])]
            if not todo:
                continue
            if len(todo) == 1:
                push = texts[todo[0]["key"]][1]
            else:  # Sammelmeldung, damit nicht z. B. 20 Pushes auf einmal kommen
                lines = [f"{texts[m['key']][0]} {m['summary']} ({m['city'] or m['location']})" for m in todo[:6]]
                more = len(todo) - len(lines)
                head = f"{len(todo)} Termine ohne teilAuto-Buchung:" if de else f"{len(todo)} appointments without teilAuto booking:"
                push = head + "\n" + "\n".join(lines) + (f"\n+{more}" if more > 0 else "")
            try:
                await self.hass.services.async_call("notify", service, {"title": title, "message": push}, blocking=True)
            except HomeAssistantError as err:
                _LOGGER.warning("Benachrichtigung über notify.%s fehlgeschlagen: %s", service, err)
                continue
            for m in todo:
                pushed.setdefault(m["key"], []).append(service)
            self._dirty = True

    # --------------------------------------------------------------- Aktualisierung
    async def _async_update_data(self) -> dict[str, Any]:
        if self._state is None:
            await self._load()
        assert self._state is not None
        state = self._state
        data = self.config_entry.data
        history = int(self._opt(CONF_HISTORY_DAYS, DEFAULT_HISTORY_DAYS))
        if self._opt(CONF_CALENDARS, []):
            # Für den Kalenderabgleich müssen auch weit im Voraus gebuchte Fahrten gefunden werden.
            history = max(history, int(self._opt(CONF_LOOKAHEAD_DAYS, DEFAULT_LOOKAHEAD_DAYS)))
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
                    "photo_status": "not_checked",
                    "photo_remote": None,
                    "latitude": None,
                    "longitude": None,
                }
            )
        bookings.sort(key=lambda b: b["start"])

        for booking in bookings[:MAX_ENRICHED_BOOKINGS]:
            booking["photo"] = await self._photo_for(booking["model"])
            booking["photo_remote"] = (self._state["photos"].get(booking["model"]) or {}).get("url")
            if booking["photo"] is None:
                booking["photo_status"] = "disabled" if not self._opt(CONF_PHOTOS, True) else "not_found"
            elif booking["photo"].startswith("https://"):
                booking["photo_status"] = "remote_only"  # lokales Zwischenspeichern fehlgeschlagen
            else:
                booking["photo_status"] = "ok"
            coords = await self._coords_for(booking["location"])
            if coords:
                booking["latitude"], booking["longitude"] = coords

        try:
            missing, calendar_report = await self._check_calendar(bookings)
        except Exception:  # noqa: BLE001 - der Kalenderabgleich darf die Buchungsanzeige nie stören
            _LOGGER.exception("Kalenderabgleich fehlgeschlagen")
            missing, calendar_report = [], {"fehler": "Kalenderabgleich fehlgeschlagen, Details im Protokoll"}

        if self._dirty:
            await self._save()

        stats: dict[str, Any] = {"mails_found": self._mails_found, "mails_stored": len(state["events"])}
        for ev in state["events"].values():
            label = ev.get("kind") or f"rejected_{ev.get('reason', 'unknown')}"
            stats[label] = stats.get(label, 0) + 1

        return {"bookings": bookings, "next": bookings[0] if bookings else None, "missing": missing, "calendar_report": calendar_report, "stats": stats}

    async def async_clear_caches(self) -> None:
        """Leert Foto- und Ortszwischenspeicher (Dienst 'clear_cache') und holt alles neu."""
        if self._state is None:
            await self._load()
        assert self._state is not None
        st = self._state
        st["photos"], st["files"], st["geo"], st["geo_events"], st["home"] = {}, {}, {}, {}, None
        folder = photo_dir(self.hass)

        def _wipe() -> None:
            if folder.is_dir():
                for item in folder.iterdir():
                    if item.is_file():
                        item.unlink()

        await self.hass.async_add_executor_job(_wipe)
        await self._save()
        await self.async_request_refresh()

    async def async_remove_store(self) -> None:
        await self._store.async_remove()
