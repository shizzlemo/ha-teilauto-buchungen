"""Schlanker, rein lesender IMAP-Zugriff (läuft im Executor)."""
from __future__ import annotations

import imaplib
import ssl
from datetime import datetime, timedelta

from .booking_parser import SENDER

_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
MAX_MESSAGES_PER_POLL = 200
MAX_MESSAGE_BYTES = 2_000_000


class ImapAuthError(Exception):
    """Anmeldung fehlgeschlagen."""


class ImapConnectError(Exception):
    """Verbindung fehlgeschlagen."""


def _connect(host: str, port: int, user: str, password: str) -> imaplib.IMAP4_SSL:
    try:
        # Wichtig: ein geprüfter SSL-Kontext, der imaplib-Standard prüft keine Zertifikate.
        conn = imaplib.IMAP4_SSL(host, port, ssl_context=ssl.create_default_context(), timeout=30)
    except (OSError, imaplib.IMAP4.error) as err:
        raise ImapConnectError(str(err)) from err
    try:
        conn.login(user, password)
    except imaplib.IMAP4.error as err:
        try:
            conn.logout()
        except (OSError, imaplib.IMAP4.error):
            pass
        raise ImapAuthError(str(err)) from err
    return conn


def _select_readonly(conn: imaplib.IMAP4_SSL, folder: str) -> str:
    name = folder if folder.startswith('"') else f'"{folder}"'
    typ, _ = conn.select(name, readonly=True)  # readonly: nichts wird verändert
    if typ != "OK":
        raise ImapConnectError(f"Ordner nicht gefunden: {folder}")
    _, resp = conn.response("UIDVALIDITY")
    return resp[0].decode() if resp and resp[0] else "0"


def test_connection(host: str, port: int, user: str, password: str, folder: str) -> None:
    conn = _connect(host, port, user, password)
    try:
        _select_readonly(conn, folder)
    finally:
        try:
            conn.logout()
        except (OSError, imaplib.IMAP4.error):
            pass


def fetch_new_messages(
    host: str,
    port: int,
    user: str,
    password: str,
    folder: str,
    history_days: int,
    known_keys: set[str],
) -> tuple[str, dict[str, bytes], int]:
    """Holt neue Mails von teilAuto. Gibt (UIDVALIDITY, {schlüssel: rohdaten}, Treffer) zurück."""
    conn = _connect(host, port, user, password)
    try:
        validity = _select_readonly(conn, folder)
        since = datetime.now() - timedelta(days=history_days)
        since_s = f"{since.day:02d}-{_MONTHS[since.month - 1]}-{since.year}"
        typ, data = conn.uid("SEARCH", None, "FROM", SENDER, "SINCE", since_s)
        if typ != "OK" or not data or not data[0]:
            return validity, {}, 0
        uids = data[0].split()
        result: dict[str, bytes] = {}
        for uid in uids:
            key = f"{validity}:{uid.decode()}"
            if key in known_keys:
                continue
            if len(result) >= MAX_MESSAGES_PER_POLL:
                break
            # BODY.PEEK setzt kein \Seen-Flag.
            typ, msg_data = conn.uid("FETCH", uid, "(BODY.PEEK[])")
            if typ != "OK" or not msg_data or not isinstance(msg_data[0], tuple):
                continue
            raw = msg_data[0][1]
            if isinstance(raw, bytes) and len(raw) <= MAX_MESSAGE_BYTES:
                result[key] = raw
        return validity, result, len(uids)
    finally:
        try:
            conn.logout()
        except (OSError, imaplib.IMAP4.error):
            pass
