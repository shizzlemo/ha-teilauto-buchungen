"""Tests für den Parser (ohne Home Assistant)."""
import importlib.util
from email.message import EmailMessage
from pathlib import Path

_PATH = Path(__file__).parents[1] / "custom_components" / "teilauto_bookings" / "booking_parser.py"
_spec = importlib.util.spec_from_file_location("booking_parser", _PATH)
bp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bp)

AUTH = "mx.example.net; dkim=pass header.i=@teilauto.net header.s=x; spf=pass smtp.mailfrom=info@teilauto.net"


def make_mail(subject, body_lines, *, auth=AUTH, sender="teilAuto <info@teilauto.net>"):
    msg = EmailMessage()
    if auth:
        msg["Authentication-Results"] = auth
    msg["From"] = sender
    msg["To"] = "max@example.com"
    msg["Date"] = "Wed, 16 Dec 2026 09:07:58 +0100"
    msg["Subject"] = subject
    html = "<html><body><p>Guten Tag,</p><p>" + "<br />\n".join(body_lines) + "</p></body></html>"
    msg.set_content(html, subtype="html", charset="utf-8")
    return msg.as_bytes()


NEW = make_mail(
    "Buchung vom Do, 17.12.2026, 09:00 für Max Mustermann mit L-TA 4144 Einkaufen",
    [
        "Fahrzeug: Renault Megane Grandtour L-TA 4144",
        "Standort: Senffstr. 23, Kröllwitz, Halle",
        "Buchungszeitraum: Do, 17.12.2026, 09:00 - Do, 17.12.2026, 14:00",
        "Bemerkung: Einkaufen",
    ],
)
CHANGE = make_mail(
    "Änderung der Buchung vom Mo, 16.11.2026, 19:45 für Max Mustermann",
    [
        "Fahrzeug: Ford Transit Custom 9-Sitzer, L-TA 7605,",
        "Standort: Heide-Süd (Theodor-Lieser-Str. 4), Heide Süd, Halle",
        "bisheriger Buchungszeitraum: Mo, 16.11.2026, 21:30 - ",
        "neuer Buchungszeitraum: Mo, 16.11.2026, 19:45 - Di, 17.11.2026, 21:30",
        "Bemerkung:\xa0Kindergeburtstag",
    ],
)
CANCEL = make_mail(
    "Storno der Buchung vom Do, 17.12.2026, 09:00 für Max Mustermann",
    [
        "Fahrzeug: Renault Megane Grandtour, L-TA 4144,",
        "Standort: Senffstr. 23, Kröllwitz, Halle",
        "Buchungszeitraum: Do, 17.12.2026, 09:00 - Do, 17.12.2026, 14:00",
    ],
)


def test_new_booking():
    ev = bp.parse_email(NEW)
    assert ev["kind"] == "new"
    assert ev["model"] == "Renault Megane Grandtour"
    assert ev["plate"] == "L-TA 4144"
    assert ev["start"] == "2026-12-17T09:00:00" and ev["end"] == "2026-12-17T14:00:00"
    assert ev["remark"] == "Einkaufen"


def test_change_uses_new_and_old_period():
    ev = bp.parse_email(CHANGE)
    assert ev["kind"] == "change"
    assert ev["model"] == "Ford Transit Custom"
    assert ev["old_start"] == "2026-11-16T21:30:00"
    assert ev["start"] == "2026-11-16T19:45:00" and ev["end"] == "2026-11-17T21:30:00"
    assert ev["remark"] == "Kindergeburtstag"


def test_replay_cancel_removes_booking():
    events = [bp.parse_email(NEW), bp.parse_email(CANCEL)]
    events[1]["mail_date"] = "2026-12-16T10:00:00+00:00"
    assert bp.replay(events) == {}
    assert len(bp.replay(events[:1])) == 1


def test_replay_change_replaces_old():
    base = {"kind": "new", "start": "2026-11-16T21:30:00", "end": None, "location": "X", "mail_date": "2026-11-01T00:00:00+00:00"}
    change = {"kind": "change", "start": "2026-11-16T19:45:00", "old_start": "2026-11-16T21:30:00", "end": None, "location": "X", "mail_date": "2026-11-02T00:00:00+00:00"}
    result = bp.replay([change, base])
    assert list(result) == ["2026-11-16T19:45:00|X"]


def test_rejects_failed_dkim_wrong_sender_and_other_subjects():
    assert bp.parse_email(make_mail("Buchung vom Do, 17.12.2026, 09:00 für X", ["Buchungszeitraum: Do, 17.12.2026, 09:00 - Do, 17.12.2026, 10:00"], auth="mx; dkim=fail header.i=@teilauto.net")) is None
    assert bp.parse_email(make_mail("Buchung vom Do, 17.12.2026, 09:00 für X", ["Buchungszeitraum: Do, 17.12.2026, 09:00 - Do, 17.12.2026, 10:00"], auth=None)) is None
    assert bp.parse_email(make_mail("Buchung vom Do, 17.12.2026, 09:00 für X", ["Buchungszeitraum: Do, 17.12.2026, 09:00 - Do, 17.12.2026, 10:00"], sender="evil@example.com")) is None
    assert bp.parse_email(make_mail("Newsletter", ["Hallo"])) is None
    # DKIM für eine fremde Domain bei teilauto.net nur als SPF-Absender genügt nicht
    assert bp.parse_email(make_mail("Buchung vom Do, 17.12.2026, 09:00 für X", ["Buchungszeitraum: Do, 17.12.2026, 09:00 - Do, 17.12.2026, 10:00"], auth="mx; dkim=pass header.i=@evil.com; spf=pass smtp.mailfrom=info@teilauto.net")) is None


def test_non_strict_accepts_missing_auth():
    assert bp.parse_email(NEW.replace(b"Authentication-Results", b"X-Other"), strict=False) is not None


def test_geocode_queries():
    assert bp.geocode_queries("Senffstr. 23, Kröllwitz, Halle")[0] == "Senffstr. 23, Halle (Saale)"
    assert bp.geocode_queries("Heide-Süd (Theodor-Lieser-Str. 4), Heide Süd, Halle")[0] == "Theodor-Lieser-Str. 4, Halle (Saale)"


def test_overrides_and_coordinates():
    assert bp.parse_overrides("Megane = /local/m.jpg\nkaputt") == {"megane": "/local/m.jpg"}
    assert bp.parse_coordinates("51.5, 11.9") == (51.5, 11.9)
    assert bp.parse_coordinates("99, 11") is None


def test_reject_reasons():
    body = ["Buchungszeitraum: Do, 17.12.2026, 09:00 - Do, 17.12.2026, 10:00"]
    for mail, expected in (
        (make_mail("Buchung vom Do, 17.12.2026, 09:00 für X", body, auth="mx; dkim=fail header.i=@teilauto.net"), "dkim"),
        (make_mail("Buchung vom Do, 17.12.2026, 09:00 für X", body, sender="evil@example.com"), "sender"),
        (make_mail("Newsletter", body), "subject"),
        (make_mail("Buchung vom Do, 17.12.2026, 09:00 für X", ["Fahrzeug: Auto"]), "no_period"),
    ):
        reasons = []
        assert bp.parse_email(mail, reject=reasons) is None
        assert reasons == [expected]


def test_versions_are_consistent():
    import json
    import re

    base = _PATH.parent
    manifest = json.loads((base / "manifest.json").read_text(encoding="utf-8"))["version"]
    const = re.search(r'^VERSION = "([^"]+)"', (base / "const.py").read_text(encoding="utf-8"), re.M).group(1)
    card = re.search(r'CARD_VERSION = "([^"]+)"', (base / "frontend" / "teilauto-booking-card.js").read_text(encoding="utf-8")).group(1)
    assert manifest == const == card


def test_changelog_has_entry_for_current_version():
    import json
    import re

    root = _PATH.parents[2]
    version = json.loads((_PATH.parent / "manifest.json").read_text(encoding="utf-8"))["version"]
    changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    assert re.search(rf"^## \[{re.escape(version)}\] - \d{{4}}-\d{{2}}-\d{{2}}$", changelog, re.M)
    section = re.search(rf"^## \[{re.escape(version)}\].*?(?=^## \[|\Z)", changelog, re.M | re.S).group(0)
    assert len(section.strip().splitlines()) > 2  # nicht leer


def test_geocode_queries_place_name_without_house_number():
    q = bp.geocode_queries("Medikum Kröllwitz (Grellstraße), Kröllwitz, Halle")
    assert q[0] == "Medikum Kröllwitz, Halle (Saale)"
    assert "Grellstraße, Halle (Saale)" in q
    assert q.index("Medikum Kröllwitz, Halle (Saale)") < q.index("Grellstraße, Halle (Saale)")
    assert bp.location_city("Medikum Kröllwitz (Grellstraße), Kröllwitz, Halle") == "Halle (Saale)"
    assert bp.location_city("Nur ein Ort") == ""
