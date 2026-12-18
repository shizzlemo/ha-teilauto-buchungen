# Changelog

Alle wichtigen Änderungen an diesem Projekt. Format angelehnt an [Keep a Changelog](https://keepachangelog.com/de/1.1.0/).
Zu jeder Version in `manifest.json` gehört ein Abschnitt `## [x.y.z] - Datum`; daraus entstehen die Release-Notes auf GitHub und in HACS.

## [0.3.7] - 2026-12-18
### Neu
- Benachrichtigungsdienste werden jetzt aus einer Dropdown-Liste gewählt (alle vorhandenen `notify.*`-Dienste, Handys der Companion-App zuerst, Mehrfachauswahl). Bisher gespeicherte, kommagetrennte Werte werden übernommen.
### Behoben
- Push-Benachrichtigungen: Ein Termin galt nach der ersten Meldung in Home Assistant als erledigt, auch wenn der Push nicht ankam (z. B. falscher Dienstname oder Gerät erst später hinzugefügt). Jetzt wird pro Dienst gemerkt, was angekommen ist, und Fehlendes beim nächsten Abgleich nachgesendet.

## [0.3.6] - 2026-12-18
### Behoben
- Kalenderabgleich: Ganztägige Termine werden jetzt berücksichtigt (bisher ignoriert). Datums- und Zeitangaben mit Leerzeichen statt „T“ werden ebenfalls erkannt.
### Neu
- Der Sensor „Termine ohne Buchung“ hat das Attribut `pruefung`: Es zeigt für jeden gelesenen Termin, warum er gemeldet oder nicht gemeldet wurde (gebucht, gleiche Stadt, Ort nicht aufgelöst, kein Ort …) und welche Buchungen berücksichtigt wurden.

## [0.3.5] - 2026-12-18
### Behoben
- Falsche Fahrzeugfotos (z. B. Renault Kangoo statt Opel Combo): Wikipedia- und Commons-Treffer werden nur noch verwendet, wenn Marke und Modell im Artikel- bzw. Dateinamen stehen. „VW“ und „Volkswagen“ gelten als gleich.
- Stationen mit Ortsnamen statt Hausnummer (z. B. „Medikum Kröllwitz (Grellstraße)“): Es wird zuerst nach dem Ortsnamen gesucht, Straße mit Hausnummer in Klammern bleibt die genaueste Angabe. Treffer in einer anderen Stadt werden verworfen.
### Hinweis
- Nach dem Update einmal „Zwischenspeicher leeren“ ausführen, damit Fotos und Standorte neu ermittelt werden.

## [0.3.4] - 2026-12-17
### Behoben
- Fahrzeugfotos: Wikimedia hat die Adresse der Vorschaubilder von `upload.wikimedia.org` auf `thumb.wikimedia.org` umgestellt. Bilder von der neuen Adresse wurden bisher abgelehnt, deshalb fehlten viele Fotos. Beide Adressen (und andere Wikimedia-Server) werden jetzt akzeptiert.
### Geändert
- README: Buttons „Dieses Repository in HACS öffnen“ und „Integration einrichten“ (My Home Assistant) sowie Release-Badge.
- „Foto testen“ zeigt pro Wikipedia-Treffer den Host der Bildadresse statt nur „Bild vorhanden“.

## [0.3.3] - 2026-12-17
### Neu
- Dienst `teilauto_bookings.test_photo` („Foto testen“): prüft für ein Fahrzeugmodell Schritt für Schritt Wikipedia, Commons und den Bilddownload und zeigt die lokal gespeicherten Fotodateien. Zur gezielten Fehlersuche, wenn kein Foto erscheint.
- Das Attribut `photo_remote` zeigt bei jeder Buchung die gefundene Bildadresse bei Wikimedia.

## [0.3.2] - 2026-12-16
### Neu
- Fahrzeugfoto: Findet Wikipedia kein Bild zum Modell, wird als Rückfall in Wikimedia Commons gesucht (Innenraum-, Motor- und Detailbilder werden ausgeschlossen).
- Das Attribut `photo_status` steht jetzt bei jeder Buchung im Attribut `bookings`.
- Releases: Beim Hochladen einer neuen Version legt GitHub automatisch ein Release mit diesen Notizen an, HACS zeigt dann die Versionsnummer statt eines Commit-Hashs.

## [0.3.1] - 2026-12-16
### Neu
- Kalenderabgleich: Prüfzeitraum standardmäßig 365 Tage (einstellbar bis 365). Mails werden bei aktivem Abgleich automatisch mindestens so weit zurück ausgewertet.
- Mehrere neue Termine ohne Buchung führen zu einer Sammel-Push statt vieler Einzelmeldungen.
- Dienst `teilauto_bookings.clear_cache` („Zwischenspeicher leeren“).
- Attribut `photo_status` am Sensor „Nächste Buchung“ zur Fehlersuche bei Fotos.
- Karte: Platzhalter-Symbol, wenn kein Foto vorhanden ist oder nicht lädt.
### Geändert
- Erfolglose Fotosuchen werden nur noch 1 Stunde statt 24 Stunden gemerkt; alte Fehlversuche werden verworfen.
- Fehler bei Wikipedia-Abfragen erscheinen als Warnung im Protokoll.

## [0.3.0] - 2026-12-16
### Neu
- Fahrzeugfotos werden lokal zwischengespeichert und von Home Assistant ausgeliefert (Marker auf der Karte, Foto-Entität).
- Karte: Button „Route“ öffnet die Karten-App (`maps_provider`: google, apple, osm).
- Kalenderabgleich: Termine mit Ort außerhalb der Heimatstadt ohne passende Buchung lösen eine Benachrichtigung aus (Sensor „Termine ohne Buchung“, Ereignis `teilauto_bookings_missing_booking`).

## [0.2.1] - 2026-12-16
### Behoben
- Fahrzeugfoto: Die Integration lädt das Bild selbst mit eigenem User-Agent (der Bild-Proxy lieferte Fehler 500) und nutzt Standard-Thumbnailgrößen.
### Neu
- Symbol und Logo der Integration.

## [0.2.0] - 2026-12-16
### Neu
- Dashboard-Karte `custom:teilauto-booking-card` wird mit der Integration ausgeliefert und automatisch registriert.

## [0.1.1] - 2026-12-16
### Neu
- Diagnose: Ablehnungsgründe und Mailzähler als Attribute des Sensors „Anstehende Buchungen“, Zusammenfassung im Protokoll.
### Behoben
- Wegen DKIM verworfene Mails werden erneut geprüft, nachdem die Option abgeschaltet wurde.

## [0.1.0] - 2026-12-16
### Neu
- Erste Version: Buchung, Änderung und Storno aus Bestätigungsmails per IMAP, Sensoren, Fahrzeugfoto aus Wikipedia, Stationskoordinaten per Nominatim, Device-Tracker für die Karte.
