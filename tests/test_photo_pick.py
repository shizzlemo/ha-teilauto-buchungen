"""Tests für die Foto-Auswahl (ohne Home Assistant)."""
import importlib.util
from pathlib import Path

_PATH = Path(__file__).parents[1] / "custom_components" / "teilauto_bookings" / "photo_pick.py"
_spec = importlib.util.spec_from_file_location("photo_pick", _PATH)
pp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pp)


def page(title, index, mime="image/jpeg", url=None):
    url = url or f"https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/{title.replace(' ', '_')}/960px-x.jpg"
    return {"title": f"File:{title}", "index": index, "imageinfo": [{"thumburl": url, "mime": mime}]}


def test_accent_folding_and_best_match():
    pages = [
        page("Renault Mégane IV Interior.jpg", 1),
        page("Renault Mégane IV.jpg", 2),
        page("Renault Mégane IV Grandtour (2019).jpg", 3),
    ]
    assert "Grandtour" in pp.pick_commons_image(pages, "Renault Megane Grandtour")


def test_filters_mime_host_and_irrelevant_files():
    pages = [
        page("Opel Combo E.svg", 1, mime="image/svg+xml"),
        page("Opel Combo Engine.jpg", 2),
        page("Opel Combo E.jpg", 3, url="https://evil.example.com/x.jpg"),
        page("Fiat Ducato.jpg", 4),
        page("Opel Combo E (2019).jpg", 5),
    ]
    assert pp.pick_commons_image(pages, "Opel Combo").endswith("960px-x.jpg")
    assert "Combo_E_(2019)" in pp.pick_commons_image(pages, "Opel Combo")


def test_brand_abbreviation_tolerated_and_no_match():
    pages = [page("Volkswagen Caddy Maxi.jpg", 1)]
    assert pp.pick_commons_image(pages, "VW Caddy Maxi") is not None
    assert pp.pick_commons_image([page("Fiat Ducato.jpg", 1)], "VW Caddy Maxi") is None
    assert pp.pick_commons_image([], "Opel Combo") is None


def test_new_and_old_wikimedia_hosts_allowed_others_rejected():
    assert pp.is_allowed_image_url("https://thumb.wikimedia.org/wikipedia/commons/thumb/a/ab/x.jpg/960px-x.jpg")
    assert pp.is_allowed_image_url("https://upload.wikimedia.org/wikipedia/commons/a/ab/x.jpg")
    assert not pp.is_allowed_image_url("http://thumb.wikimedia.org/x.jpg")
    assert not pp.is_allowed_image_url("https://evil.example.com/x.jpg")
    assert not pp.is_allowed_image_url("https://thumb.wikimedia.org.evil.com/x.jpg")
    assert not pp.is_allowed_image_url(None)
    pages = [page("Renault Megane Grandtour.jpg", 1, url="https://thumb.wikimedia.org/wikipedia/commons/thumb/a/ab/x.jpg/960px-x.jpg")]
    assert pp.pick_commons_image(pages, "Renault Megane Grandtour").startswith("https://thumb.wikimedia.org/")


def wpage(title, index, thumb="https://thumb.wikimedia.org/wikipedia/commons/thumb/a/ab/x.jpg/960px-x.jpg"):
    return {"title": title, "index": index, "thumbnail": {"source": thumb}}


def test_wikipedia_pick_requires_matching_title():
    # Der Fehlerfall aus der Praxis: oberster Treffer ist ein Renault, gesucht wird der Opel Combo.
    pages = [wpage("Renault Kangoo", 1), wpage("Opel Combo E", 2, "https://thumb.wikimedia.org/c.jpg")]
    assert pp.pick_wikipedia_image(pages, "Opel Combo") == "https://thumb.wikimedia.org/c.jpg"
    assert pp.pick_wikipedia_image([wpage("Renault Kangoo", 1), wpage("Fiat Doblò", 2)], "Opel Combo") is None


def test_wikipedia_pick_variants():
    assert pp.pick_wikipedia_image([wpage("Renault Mégane IV", 1)], "Renault Megane Grandtour")
    assert pp.pick_wikipedia_image([wpage("VW Caddy", 1)], "VW Caddy Maxi")
    assert pp.pick_wikipedia_image([wpage("Škoda Superb III", 1)], "Skoda Superb Kombi")
    assert pp.pick_wikipedia_image([wpage("Peugeot 2008", 1)], "Peugeot 208") is None
    assert pp.pick_wikipedia_image([wpage("Renault Zoe", 1, "https://evil.example.com/x.jpg")], "Renault Zoe") is None


def test_title_matches_alias():
    assert pp.title_matches("Volkswagen Caddy Maxi", "VW Caddy Maxi")
    assert not pp.title_matches("Opel Corsa", "Opel Combo")
