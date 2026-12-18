# teilAuto Buchungen für Home Assistant

[![Release](https://img.shields.io/github/v/release/shizzlemo/ha-teilauto-buchungen)](https://github.com/shizzlemo/ha-teilauto-buchungen/releases)
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://hacs.xyz)

[![Dieses Repository in HACS öffnen.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=shizzlemo&repository=ha-teilauto-buchungen&category=integration)
[![Integration in Home Assistant einrichten.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=teilauto_bookings)

Zeigt deine [teilAuto](https://teilauto.net)-Buchungen (teilAuto & cityflitzer Mitteldeutschland) in Home Assistant an: **Buchungsdatum, Fahrzeugfoto und Standort auf der Karte**.

Die Integration liest die Bestätigungsmails von `info@teilauto.net` (Buchung, Änderung, Storno) und führt daraus die Liste deiner kommenden Buchungen. Ein Zugang zum Kundenportal ist nicht nötig. Inoffizielles Projekt, nicht mit teilAuto verbunden.

## Entitäten

| Entität | Inhalt |
|---|---|
| `sensor.teilauto_nachste_buchung` | Beginn der nächsten (oder laufenden) Buchung. Attribute: `end`, `vehicle`, `model`, `license_plate`, `location`, `remark`, `photo`, `latitude`, `longitude`, `bookings` (alle kommenden) |
| `sensor.teilauto_anstehende_buchungen` | Anzahl kommender Buchungen |
| `image.teilauto_foto_nachste_buchung` | Modellfoto des nächsten Fahrzeugs |
| `device_tracker.teilauto_station_nachste_buchung` | Position der Station; auf der Karte erscheint das Fahrzeugfoto als Marker |
| `sensor.teilauto_termine_ohne_buchung` | Anzahl Kalendertermine außerhalb der Heimatstadt ohne Buchung (Attribut `events`) |

Die genauen Entitäts-IDs können bei dir abweichen.

## Installation

**Mit einem Klick (HACS):**

1. [![Dieses Repository in HACS öffnen.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=shizzlemo&repository=ha-teilauto-buchungen&category=integration) öffnet dieses Repository in deinem Home Assistant. Beim ersten Mal fragt My Home Assistant nach der Adresse deiner Installation. HACS bietet dann an, das Repository hinzuzufügen. Anschließend herunterladen und Home Assistant neu starten.
2. [![Integration in Home Assistant einrichten.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=teilauto_bookings) startet nach dem Neustart die Einrichtung.

**Von Hand in HACS:** HACS → drei Punkte → *Benutzerdefinierte Repositories* → `https://github.com/shizzlemo/ha-teilauto-buchungen`, Kategorie *Integration* → herunterladen → neu starten.

**Ohne HACS:** Ordner `custom_components/teilauto_bookings` nach `<config>/custom_components/` kopieren und neu starten.

Danach: *Einstellungen → Geräte & Dienste → Integration hinzufügen → teilAuto Buchungen*.

## Einrichtung und Sicherheit

Die Integration braucht IMAP-Zugang zu dem Postfach, in dem die teilAuto-Mails eingehen.

**Empfehlung:** Richte ein separates Postfach ein und leite nur Mails von `info@teilauto.net` dorthin weiter (bei Gmail: Einstellungen → Filter und blockierte Adressen → Weiterleitung). Ein IMAP-Passwort lässt sich nicht auf einen Absender beschränken und gibt Zugriff auf das **gesamte** Postfach. Home Assistant speichert es unverschlüsselt in `.storage`.

Bei Gmail ist ein [App-Passwort](https://myaccount.google.com/apppasswords) nötig (Zwei-Faktor-Authentifizierung muss aktiv sein), Server `imap.gmail.com`, Port `993`.

Was die Integration tut und nicht tut:

- Zugriff **nur lesend** (Ordner schreibgeschützt geöffnet, `BODY.PEEK`): nichts wird als gelesen markiert, verschoben oder gelöscht.
- Es werden nur Mails von `info@teilauto.net` ausgewertet, und nur mit bestandener DKIM-Prüfung für `teilauto.net` im obersten `Authentication-Results`-Header (abschaltbar in den Optionen, falls deine Weiterleitung die Prüfung verfälscht).
- Gespeichert werden nur Fahrzeug, Kennzeichen, Standort, Zeitraum und Bemerkung, nicht der Rest der Mail.
- Der Kalenderabgleich ist nur aktiv, wenn du Kalender auswählst (siehe unten, mit Hinweisen zum Datenschutz).
- Verbindung zum Mailserver mit geprüftem TLS-Zertifikat.
- Nach außen gehen nur der Modellname (an Wikipedia) und die Stationsadresse (an OpenStreetMap Nominatim). Beides ist in den Optionen abschaltbar. Es werden nur Bilder von `upload.wikimedia.org` akzeptiert.

## Optionen

- **Abrufintervall** (Standard 15 min) und **Zeitraum** der berücksichtigten Mails (Standard 90 Tage). Buchungen, die länger im Voraus gemacht wurden, werden beim ersten Einrichten nicht gefunden, dafür den Zeitraum erhöhen.
- **Fahrzeugfoto** aus Wikipedia (Modellfoto, nicht das konkrete Auto). Die Bilder werden einmalig heruntergeladen und lokal unter `.storage/teilauto_bookings/photos/` abgelegt. Home Assistant liefert sie unter `/teilauto_bookings_photos/…` aus, deshalb funktionieren Karte und Marker auch unterwegs ohne Zugriff auf Wikimedia. Die Adresse ist öffentlich erreichbar, es handelt sich aber nur um öffentliche Modellfotos.
- **Koordinaten** per Nominatim. Die Station ist eine feste Position, kein Live-GPS.
- **Eigene Koordinaten**, eine Zeile pro Station, falls die automatische Suche danebenliegt:
  `Senffstr. 23 = 51.5008, 11.9890`
- **Eigene Fotos**, eine Zeile pro Modell:
  `Megane = /local/teilauto/megane.jpg`

## Dashboard-Karte (mitgeliefert)

Die Integration bringt eine eigene Karte mit und registriert sie beim Start automatisch, ein Eintrag unter *Dashboard-Ressourcen* ist nicht nötig. Nach der Installation bzw. dem Update einmal Home Assistant neu starten und die Seite im Browser mit **Strg+F5** neu laden.

Die Karte findest du im Karten-Dialog unter „teilAuto Buchung“. Per YAML:

```yaml
type: custom:teilauto-booking-card
entity: sensor.teilauto_nachste_buchung
```

Sie zeigt Fahrzeugfoto, Fahrzeug, Zeitraum („Morgen, 09:00–14:00“, „Läuft jetzt“ während der Buchung), Station, Bemerkung, eine Karte mit dem Standort und bis zu drei weitere Buchungen. Ein Klick auf den Text öffnet den Sensor. Der Button „Route in Google Maps“ startet die Navigation zur Station; auf dem Smartphone öffnet sich dabei die Maps-App.

| Option | Standard | Bedeutung |
|---|---|---|
| `entity` | – | Sensor „Nächste Buchung“ (Pflicht) |
| `show_map` | `true` | Standortkarte anzeigen |
| `map_zoom` | `15` | Zoomstufe der Karte |
| `show_upcoming` | `true` | weitere Buchungen auflisten |
| `hide_when_empty` | `false` | Karte ausblenden, wenn nichts ansteht |
| `maps_button` | `true` | Button „Route“ anzeigen, öffnet auf dem Smartphone die Karten-App |
| `maps_provider` | `google` | `google`, `apple` oder `osm` (OpenStreetMap) |
| `tracker` | automatisch | Device-Tracker der Station, nur nötig, wenn die automatische Suche nichts findet |

Für das Wallpanel kannst du `hide_when_empty: true` setzen oder die Karte in eine *Bedingte Karte* auf `sensor.teilauto_anstehende_buchungen` legen.

## Termine ohne Buchung (Kalenderabgleich)

In den Optionen kannst du einen oder mehrere **Kalender** auswählen. Die Integration prüft dann die Termine der nächsten Tage (Standard 365, einstellbar von 1 bis 365):

1. Hat der Termin einen **Ort**?
2. Liegt der Ort in einer **anderen Stadt** als deine Heimatstadt (mindestens 3 km entfernt)?
3. Gibt es **keine teilAuto-Buchung**, die den Termin samt Puffer (Standard 3 h davor und danach) berührt?

Dann bekommst du **einmal pro Termin** eine Meldung: als Benachrichtigung in Home Assistant, optional zusätzlich über Benachrichtigungsdienste (Option „Benachrichtigungsdienste“, kommagetrennt, z. B. `notify.mobile_app_pixel_9`). Kommen mehrere Termine auf einmal hinzu, gibt es eine Sammel-Push statt vieler Einzelmeldungen. Wird danach eine Buchung angelegt, verschwindet die Meldung wieder. Damit weit im Voraus gebuchte Fahrten gefunden werden, wertet die Integration bei aktivem Kalenderabgleich automatisch Mails mindestens so weit zurück aus, wie der Prüfzeitraum reicht. Ganztägige Termine werden mitgeprüft, Termine ohne Ort werden ignoriert. Warum ein Termin gemeldet wurde oder nicht, steht im Attribut `pruefung` des Sensors „Termine ohne Buchung“.

Für eigene Automationen löst die Integration außerdem das Ereignis `teilauto_bookings_missing_booking` aus (Daten: `summary`, `start`, `end`, `location`, `city`, `calendar`). Die aktuelle Liste steht im Attribut `events` des Sensors „Termine ohne Buchung“.

Die **Heimatstadt** wird aus dem Home-Assistant-Standort ermittelt. Wer das nicht möchte oder wem die Erkennung nicht passt, trägt sie in den Optionen fest ein.

**Datenschutz dazu:** Die Orte deiner Termine werden zur Auflösung an OpenStreetMap Nominatim gesendet, ebenso (einmalig) die Koordinaten deines Home-Assistant-Standorts, solange keine Heimatstadt eingetragen ist. Ohne ausgewählten Kalender passiert nichts davon. Termintitel und Beschreibungen verlassen Home Assistant nicht.

## Symbol der Integration

Das Symbol und Logo liegen im Ordner `custom_components/teilauto_bookings/brand/` (eigene Gestaltung, nicht das teilAuto-Logo). Aktuelle Home-Assistant-Versionen zeigen sie direkt aus dem Ordner an. Nach dem ersten Einspielen Home Assistant neu starten und den Browser-Cache leeren (Strg+F5).

## Fehlersuche bei Fotos

- Am Sensor „Nächste Buchung“ zeigt das Attribut `photo_status`, was los ist: `ok` (Foto lokal gespeichert), `not_found` (Wikipedia hat kein Bild zum Modell geliefert), `remote_only` (Download fehlgeschlagen, der Browser lädt direkt), `disabled` (Option aus).
- Dasselbe `photo_status` steht auch bei jeder Buchung im Attribut `bookings`.
- Findet Wikipedia kein Bild zum Modell, sucht die Integration als Rückfall in Wikimedia Commons nach einem passenden Fahrzeugfoto (Innenraum-, Motor- und Detailbilder werden ausgeschlossen).
- Im Protokoll steht pro Modell eine Zeile „Fahrzeugfoto für …“, bei Netzwerkproblemen eine Warnung mit HTTP-Status.
- Der Dienst `teilauto_bookings.test_photo` (Entwicklerwerkzeuge → Aktionen → „Foto testen“, Modellname eintragen) zeigt Schritt für Schritt, was Wikipedia und Commons liefern, ob das Bild heruntergeladen werden kann und welche Fotodateien lokal gespeichert sind. `photo_remote` zeigt die gefundene Bildadresse bei Wikimedia.
- Der Dienst `teilauto_bookings.clear_cache` (Entwicklerwerkzeuge → Aktionen → „Zwischenspeicher leeren“) löscht gemerkte Fotos und Orte und sucht alles neu.
- Bei `not_found` kannst du in den Optionen ein eigenes Foto für das Modell hinterlegen (`Megane = /local/teilauto/megane.jpg`).

## Navigation auf dem Smartphone

Der Button „Route“ öffnet einen Link der Form `https://www.google.com/maps/dir/?api=1&destination=<Koordinaten>`. In der Android-Companion-App übergibt Home Assistant solche externen Links an das System, das sie mit der Google-Maps-App öffnet, sofern diese installiert ist. Beim ersten Mal fragt Android eventuell, mit welcher App der Link geöffnet werden soll.

## Grenzen

- Poolfahrzeuge werden von teilAuto erst kurz vor Beginn konkret zugeteilt; das Kennzeichen kann sich ändern.
- Das Foto ist ein Wikipedia-Modellbild, die Trefferqualität schwankt. Dafür gibt es die eigenen Fotos.
- Funktioniert nur mit den heutigen Mailformaten. Ändert teilAuto den Text, muss der Parser angepasst werden. Bitte ein Issue mit einer anonymisierten Beispielmail eröffnen.

## Versionen und Releases

Jede Version steht in `manifest.json` und hat einen Abschnitt in `CHANGELOG.md`. Sobald eine neue Version nach `main` hochgeladen wird, legt der Workflow `.github/workflows/release.yml` automatisch ein GitHub-Release `vX.Y.Z` mit den Changelog-Notizen an. HACS zeigt dadurch „Version 0.3.2 installiert, 0.3.3 verfügbar“ samt Release-Notes statt Commit-Hashs. Falls ein Release einmal fehlt: *Actions → Release → Run workflow*. Hinweis: Beim Hochladen per Drag-and-drop wird der versteckte Ordner `.github` von manchen Browsern übersprungen; dann die Datei `release.yml` in GitHub über *Add file → Create new file* mit dem Namen `.github/workflows/release.yml` anlegen.

## Entwicklung

Der Parser (`booking_parser.py`) hat keine Home-Assistant-Abhängigkeit: `pip install pytest && pytest`. Die Karte (`frontend/teilauto-booking-card.js`) kommt ohne Build-Schritt aus. Versionsnummern in `manifest.json`, `const.py` und der Karte müssen übereinstimmen (wird getestet).

Lizenz: MIT
