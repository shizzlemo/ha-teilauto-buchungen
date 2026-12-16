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
