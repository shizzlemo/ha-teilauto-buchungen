"""Konstanten für teilAuto Buchungen."""
from __future__ import annotations

DOMAIN = "teilauto_bookings"
VERSION = "0.3.7"  # muss mit manifest.json und frontend/teilauto-booking-card.js übereinstimmen
CARD_URL_BASE = "/teilauto_bookings_static"
CARD_FILE = "teilauto-booking-card.js"
PHOTO_URL_BASE = "/teilauto_bookings_photos"
EVENT_MISSING = "teilauto_bookings_missing_booking"

CONF_FOLDER = "folder"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_HISTORY_DAYS = "history_days"
CONF_STRICT_AUTH = "strict_auth"
CONF_PHOTOS = "photos"
CONF_GEOCODE = "geocode"
CONF_STATIONS = "stations"
CONF_PHOTO_OVERRIDES = "photo_overrides"
CONF_CALENDARS = "calendars"
CONF_LOOKAHEAD_DAYS = "lookahead_days"
CONF_BUFFER_HOURS = "buffer_hours"
CONF_NOTIFY_SERVICES = "notify_services"
CONF_HOME_CITY = "home_city"

DEFAULT_HOST = "imap.gmail.com"
DEFAULT_PORT = 993
DEFAULT_FOLDER = "INBOX"
DEFAULT_SCAN_INTERVAL = 15  # Minuten
DEFAULT_HISTORY_DAYS = 90
DEFAULT_LOOKAHEAD_DAYS = 365
DEFAULT_BUFFER_HOURS = 3
MIN_OUTSIDE_KM = 3.0
MAX_EVENT_GEOCODES_PER_POLL = 3

STORE_VERSION = 1
PARSER_VERSION = 2  # erhöhen, wenn der Parser geändert wurde: Mails werden dann neu ausgewertet
MAX_ENRICHED_BOOKINGS = 5
NEGATIVE_CACHE_SECONDS = 24 * 3600
PHOTO_NEGATIVE_CACHE_SECONDS = 3600

USER_AGENT = (
    "HomeAssistant-teilauto_bookings/0.3.7 "
    "(+https://github.com/shizzlemo/ha-teilauto-buchungen)"
)
