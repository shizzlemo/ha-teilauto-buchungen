"""Tests für den Kalenderabgleich (ohne Home Assistant)."""
import importlib.util
from datetime import datetime, timedelta
from pathlib import Path

_PATH = Path(__file__).parents[1] / "custom_components" / "teilauto_bookings" / "planning.py"
_spec = importlib.util.spec_from_file_location("planning", _PATH)
pl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pl)

HALLE = (51.4825, 11.9700)
LEIPZIG = (51.3397, 12.3731)


def test_normalize_city():
    assert pl.normalize_city("Halle (Saale)") == pl.normalize_city("Halle") == "halle"
    assert pl.normalize_city("Frankfurt am Main") == "frankfurt am main"
    assert pl.normalize_city(None) == ""


def test_distance_halle_leipzig():
    assert 28 < pl.haversine_km(HALLE, LEIPZIG) < 35


def test_is_outside():
    assert pl.is_outside("Halle (Saale)", HALLE, "Leipzig", LEIPZIG) is True
    assert pl.is_outside("Halle (Saale)", HALLE, "Halle", (51.49, 11.98)) is False
    assert pl.is_outside("Halle (Saale)", HALLE, None, (None, None)) is None
    assert pl.is_outside("", HALLE, "Leipzig", LEIPZIG) is None
    # andere Stadtbezeichnung, aber direkt nebenan: nicht als 'außerhalb' werten
    assert pl.is_outside("Halle (Saale)", HALLE, "Kabelsketal", (51.4826, 11.9701)) is False


def test_covered_with_buffer():
    start = datetime(2026, 12, 18, 10, 0)
    end = datetime(2026, 12, 18, 12, 0)
    buf = timedelta(hours=3)
    # Buchung endet 2 h vor dem Termin: durch den Puffer berührt
    assert pl.covered(start, end, [(datetime(2026, 12, 18, 6, 0), datetime(2026, 12, 18, 8, 0))], buf)
    # Buchung am Vortag: nicht berührt
    assert not pl.covered(start, end, [(datetime(2026, 12, 17, 9, 0), datetime(2026, 12, 17, 14, 0))], buf)
    assert not pl.covered(start, end, [], buf)
    # Buchung deckt den ganzen Tag ab
    assert pl.covered(start, end, [(datetime(2026, 12, 18, 0, 0), datetime(2026, 12, 18, 23, 0))], timedelta(0))


def test_parse_when_variants():
    from datetime import date, timezone

    tz = timezone(timedelta(hours=1))
    assert pl.parse_when("2026-12-19T10:00:00+01:00", tz) == (datetime(2026, 12, 19, 10, 0, tzinfo=tz), False)
    assert pl.parse_when("2026-12-19 10:00:00", tz) == (datetime(2026, 12, 19, 10, 0, tzinfo=tz), False)  # Leerzeichen statt T
    assert pl.parse_when("2026-12-19", tz) == (datetime(2026, 12, 19, 0, 0, tzinfo=tz), True)  # ganztägig
    assert pl.parse_when(date(2026, 12, 19), tz)[1] is True
    assert pl.parse_when(datetime(2026, 12, 19, 8, 0), tz)[0].tzinfo == tz
    assert pl.parse_when("", tz) is None and pl.parse_when("kein Datum", tz) is None and pl.parse_when(None, tz) is None


def test_all_day_event_over_weekend_is_covered_by_weekend_booking():
    from datetime import timezone

    tz = timezone(timedelta(hours=1))
    start, _ = pl.parse_when("2026-12-19", tz)
    end, _ = pl.parse_when("2026-12-21", tz)  # Sa+So, Ende exklusiv
    booking = (datetime(2026, 12, 19, 8, 0, tzinfo=tz), datetime(2026, 12, 21, 8, 0, tzinfo=tz))
    assert pl.covered(start, end, [booking], timedelta(hours=3))
    assert not pl.covered(start, end, [], timedelta(hours=3))
