"""Parser für teilAuto-Buchungsmails.

Dieses Modul hat bewusst KEINE Abhängigkeit zu Home Assistant, damit es
isoliert getestet werden kann. Es wertet ausschließlich lokal aus: keine
Netzwerkzugriffe, kein eval, keine Ausführung von Inhalten aus den Mails.
"""
from __future__ import annotations

import html
import re
from datetime import UTC, datetime
from email import policy
from email.message import Message
from email.parser import BytesParser
from email.utils import parseaddr, parsedate_to_datetime
from typing import Any

SENDER = "info@teilauto.net"

KIND_NEW = "new"
KIND_CHANGE = "change"
KIND_CANCEL = "cancel"

_DATETIME = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4}),?\s*(\d{1,2}):(\d{2})")
_FIELD = re.compile(
    r"^\s*(bisheriger Buchungszeitraum|neuer Buchungszeitraum|Buchungszeitraum"
    r"|Fahrzeug|Standort|Bemerkung)\s*:\s*(.*?)\s*$",
    re.M,
)
_PLATE = re.compile(r"\b([A-ZÄÖÜ]{1,3}-[A-Z]{1,2}\s?\d{1,4}[EH]?)\b")
_TAG = re.compile(r"<[^>]+>")
_BREAK = re.compile(r"<\s*br\s*/?\s*>|</\s*p\s*>", re.I)
# Nur eine bestandene DKIM-Prüfung für die Domain teilauto.net zählt.
_DKIM_OK = re.compile(
    r"dkim=pass[^;]*header\.(?:i=@|d=)(?:[\w-]+\.)*teilauto\.net\b", re.I
)


def _kind(subject: str) -> str | None:
    s = subject.strip().lower()
    if s.startswith("storno der buchung"):
        return KIND_CANCEL
    if s.startswith("änderung der buchung"):
        return KIND_CHANGE
    if s.startswith("buchung vom"):
        return KIND_NEW
    return None


def _html_to_text(raw: str) -> str:
    raw = _BREAK.sub("\n", raw)
    raw = _TAG.sub("", raw)
    return html.unescape(raw).replace("\xa0", " ")


def _body_text(msg: Message) -> str:
    plain = html_part = None
    for part in msg.walk():
        if part.is_multipart() or part.get_content_disposition() == "attachment":
            continue
        ctype = part.get_content_type()
        if ctype not in ("text/plain", "text/html"):
            continue
        try:
            content = part.get_content()
        except (LookupError, ValueError):
            continue
        if ctype == "text/plain" and plain is None:
            plain = content
        elif ctype == "text/html" and html_part is None:
            html_part = content
    if plain:
        return plain.replace("\xa0", " ")
    if html_part:
        return _html_to_text(html_part)
    return ""


def _auth_ok(msg: Message) -> bool:
    """Prüft den obersten Authentication-Results-Header.

    Der oberste Header stammt vom zuletzt empfangenden Server; weiter unten
    stehende Header könnten vom Absender selbst eingeschleust worden sein.
    """
    headers = msg.get_all("Authentication-Results") or []
    return bool(headers) and bool(_DKIM_OK.search(str(headers[0])))


def _datetimes(text: str) -> list[datetime]:
    result = []
    for d, m, y, hh, mm in _DATETIME.findall(text):
        try:
            result.append(datetime(int(y), int(m), int(d), int(hh), int(mm)))
        except ValueError:
            continue
    return result


def clean_model(vehicle: str) -> str:
    """Entfernt Kennzeichen und Zusätze, übrig bleibt das Modell."""
    s = _PLATE.sub("", vehicle).replace(",", " ")
    s = re.sub(r"\b(Automatik|Automatic|Pool)\b", "", s, flags=re.I)
    s = re.sub(r"\b\d+-?Sitzer\b", "", s, flags=re.I)
    return " ".join(s.split())


def _mail_date(msg: Message) -> str:
    try:
        return parsedate_to_datetime(str(msg["Date"])).astimezone(UTC).isoformat()
    except (TypeError, ValueError):
        return "1970-01-01T00:00:00+00:00"


def parse_email(
    raw: bytes, *, strict: bool = True, reject: list[str] | None = None
) -> dict[str, Any] | None:
    """Wertet eine Mail aus. Gibt None zurück, wenn sie keine Buchungsmail ist.

    Der Grund einer Ablehnung wird an `reject` angehängt (parse_error, sender,
    dkim, subject, no_period).
    """

    def _no(reason: str) -> None:
        if reject is not None:
            reject.append(reason)
        return None

    try:
        msg = BytesParser(policy=policy.default).parsebytes(raw)
    except Exception:  # noqa: BLE001 - defekte Mails dürfen nie die Integration stören
        return _no("parse_error")

    if parseaddr(str(msg.get("From", "")))[1].lower() != SENDER:
        return _no("sender")
    if strict and not _auth_ok(msg):
        return _no("dkim")

    kind = _kind(str(msg.get("Subject", "")).replace("\n", " "))
    if kind is None:
        return _no("subject")

    fields: dict[str, list[str]] = {}
    for key, value in _FIELD.findall(_body_text(msg)):
        fields.setdefault(key, []).append(value)

    def first(name: str) -> str:
        return (fields.get(name) or [""])[0]

    old_start = None
    if kind == KIND_CHANGE:
        new_dts = _datetimes(first("neuer Buchungszeitraum"))
        old_dts = _datetimes(first("bisheriger Buchungszeitraum"))
        old_start = old_dts[0].isoformat() if old_dts else None
    else:
        new_dts = _datetimes(first("Buchungszeitraum"))
    if not new_dts:
        return _no("no_period")

    vehicle = first("Fahrzeug").strip().strip(",").strip()
    plate_match = _PLATE.search(vehicle)
    return {
        "kind": kind,
        "vehicle": vehicle,
        "model": clean_model(vehicle),
        "plate": plate_match.group(1) if plate_match else "",
        "location": first("Standort").strip().strip(","),
        "remark": first("Bemerkung"),
        "start": new_dts[0].isoformat(),
        "end": new_dts[1].isoformat() if len(new_dts) > 1 else None,
        "old_start": old_start,
        "mail_date": _mail_date(msg),
    }


def _key(start: str, location: str) -> str:
    return f"{start}|{location}"


def _drop(active: dict[str, dict], start: str, location: str) -> None:
    key = _key(start, location)
    if key in active:
        del active[key]
        return
    for k, v in list(active.items()):
        if v["start"] == start:  # Standort leicht anders geschrieben
            del active[k]
            return


def replay(events: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Spielt Buchung/Änderung/Storno in Mail-Reihenfolge ab."""
    active: dict[str, dict[str, Any]] = {}
    for ev in sorted(events, key=lambda e: e.get("mail_date", "")):
        kind = ev.get("kind")
        if kind == KIND_NEW:
            active[_key(ev["start"], ev["location"])] = ev
        elif kind == KIND_CANCEL:
            _drop(active, ev["start"], ev["location"])
        elif kind == KIND_CHANGE:
            _drop(active, ev.get("old_start") or ev["start"], ev["location"])
            active[_key(ev["start"], ev["location"])] = ev
    return active


def _city_of(location: str) -> str:
    parts = [p.strip() for p in location.split(",") if p.strip()]
    city = parts[-1] if len(parts) > 1 else ""
    return "Halle (Saale)" if city.lower() == "halle" else city  # teilAuto-Gründungsstadt


def location_city(location: str) -> str:
    """Stadtname am Ende der Ortsangabe ('… , Kröllwitz, Halle' -> 'Halle (Saale)')."""
    return _city_of(location)


def geocode_queries(location: str) -> list[str]:
    """Erzeugt Suchbegriffe für die Adresssuche, vom besten zum gröbsten.

    teilAuto nennt Stationen teils mit Hausnummer ('Senffstr. 23'), teils mit einem
    Ortsnamen und nur dem Straßennamen ('Medikum Kröllwitz (Grellstraße)'). Mit
    Hausnummer ist die Adresse am genauesten, ohne Hausnummer der Ortsname.
    """
    loc = location.strip()
    parts = [p.strip() for p in loc.split(",") if p.strip()]
    city = _city_of(loc)
    paren = re.search(r"\(([^)]+)\)", loc)
    first = parts[0] if parts else loc
    name = re.sub(r"\s*\([^)]*\)", "", first).strip()

    def join(*items: str) -> str:
        return ", ".join(i for i in items if i)

    queries: list[str] = []
    if paren:
        inside = paren.group(1).strip()
        if re.search(r"\d", inside):  # Straße mit Hausnummer in Klammern
            queries += [join(inside, city), join(name, city)]
        else:  # nur Straße: der Ortsname ist genauer
            queries += [join(name, city), join(name, inside, city), join(inside, city)]
    else:
        queries.append(join(first, city))
    queries.append(re.sub(r"\s*\([^)]*\)", "", loc))
    seen: set[str] = set()
    return [q for q in queries if q and not (q in seen or seen.add(q))]


def parse_overrides(text: str) -> dict[str, str]:
    """Liest Zeilen der Form 'Schlüssel = Wert' (Schlüssel kleingeschrieben)."""
    result: dict[str, str] = {}
    for line in (text or "").splitlines():
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        if key.strip() and value.strip():
            result[key.strip().lower()] = value.strip()
    return result


def parse_coordinates(value: str) -> tuple[float, float] | None:
    try:
        lat_s, lon_s = value.replace(";", ",").split(",")
        lat, lon = float(lat_s), float(lon_s)
    except ValueError:
        return None
    if -90 <= lat <= 90 and -180 <= lon <= 180:
        return lat, lon
    return None
