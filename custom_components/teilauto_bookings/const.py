"""Konstanten für teilAuto Buchungen."""
from __future__ import annotations

DOMAIN = "teilauto_bookings"
VERSION = "0.2.0"  # muss mit manifest.json und frontend/teilauto-booking-card.js übereinstimmen
CARD_URL_BASE = "/teilauto_bookings_static"
CARD_FILE = "teilauto-booking-card.js"

CONF_FOLDER = "folder"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_HISTORY_DAYS = "history_days"
CONF_STRICT_AUTH = "strict_auth"
CONF_PHOTOS = "photos"
CONF_GEOCODE = "geocode"
CONF_STATIONS = "stations"
CONF_PHOTO_OVERRIDES = "photo_overrides"

DEFAULT_HOST = "imap.gmail.com"
DEFAULT_PORT = 993
DEFAULT_FOLDER = "INBOX"
DEFAULT_SCAN_INTERVAL = 15  # Minuten
DEFAULT_HISTORY_DAYS = 90

STORE_VERSION = 1
PARSER_VERSION = 2  # erhöhen, wenn der Parser geändert wurde: Mails werden dann neu ausgewertet
MAX_ENRICHED_BOOKINGS = 5
NEGATIVE_CACHE_SECONDS = 24 * 3600

USER_AGENT = (
    "HomeAssistant-teilauto_bookings/0.2.0 "
    "(+https://github.com/shizzlemo/ha-teilauto-buchungen)"
)
