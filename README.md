# teilAuto Buchungen für Home Assistant

Zeigt deine [teilAuto](https://teilauto.net)-Buchungen (teilAuto & cityflitzer Mitteldeutschland) in Home Assistant an: **Buchungsdatum, Fahrzeugfoto und Standort auf der Karte**.

Die Integration liest die Bestätigungsmails von `info@teilauto.net` (Buchung, Änderung, Storno) und führt daraus die Liste deiner kommenden Buchungen. Ein Zugang zum Kundenportal ist nicht nötig. Inoffizielles Projekt, nicht mit teilAuto verbunden.

## Entitäten

| Entität | Inhalt |
|---|---|
| `sensor.teilauto_nachste_buchung` | Beginn der nächsten (oder laufenden) Buchung. Attribute: `end`, `vehicle`, `model`, `license_plate`, `location`, `remark`, `photo`, `latitude`, `longitude`, `bookings` (alle kommenden) |
| `sensor.teilauto_anstehende_buchungen` | Anzahl kommender Buchungen |
| `image.teilauto_foto_nachste_buchung` | Modellfoto des nächsten Fahrzeugs |
| `device_tracker.teilauto_station_nachste_buchung` | Position der Station, für die Karten-Karte |

Die genauen Entitäts-IDs können bei dir abweichen.

## Installation

**HACS:** HACS → drei Punkte → *Benutzerdefinierte Repositories* → URL dieses Repositories, Kategorie *Integration* → installieren → Home Assistant neu starten.

**Manuell:** Ordner `custom_components/teilauto_bookings` nach `<config>/custom_components/` kopieren und neu starten.

Danach: *Einstellungen → Geräte & Dienste → Integration hinzufügen → teilAuto Buchungen*.

## Einrichtung und Sicherheit

Die Integration braucht IMAP-Zugang zu dem Postfach, in dem die teilAuto-Mails eingehen.

**Empfehlung:** Richte ein separates Postfach ein und leite nur Mails von `info@teilauto.net` dorthin weiter (bei Gmail: Einstellungen → Filter und blockierte Adressen → Weiterleitung). Ein IMAP-Passwort lässt sich nicht auf einen Absender beschränken und gibt Zugriff auf das **gesamte** Postfach. Home Assistant speichert es unverschlüsselt in `.storage`.

Bei Gmail ist ein [App-Passwort](https://myaccount.google.com/apppasswords) nötig (Zwei-Faktor-Authentifizierung muss aktiv sein), Server `imap.gmail.com`, Port `993`.

Was die Integration tut und nicht tut:

- Zugriff **nur lesend** (Ordner schreibgeschützt geöffnet, `BODY.PEEK`): nichts wird als gelesen markiert, verschoben oder gelöscht.
- Es werden nur Mails von `info@teilauto.net` ausgewertet, und nur mit bestandener DKIM-Prüfung für `teilauto.net` im obersten `Authentication-Results`-Header (abschaltbar in den Optionen, falls deine Weiterleitung die Prüfung verfälscht).
- Gespeichert werden nur Fahrzeug, Kennzeichen, Standort, Zeitraum und Bemerkung, nicht der Rest der Mail.
- Verbindung zum Mailserver mit geprüftem TLS-Zertifikat.
- Nach außen gehen nur der Modellname (an Wikipedia) und die Stationsadresse (an OpenStreetMap Nominatim). Beides ist in den Optionen abschaltbar. Es werden nur Bilder von `upload.wikimedia.org` akzeptiert.

## Optionen

- **Abrufintervall** (Standard 15 min) und **Zeitraum** der berücksichtigten Mails (Standard 90 Tage). Buchungen, die länger im Voraus gemacht wurden, werden beim ersten Einrichten nicht gefunden, dafür den Zeitraum erhöhen.
- **Fahrzeugfoto** aus Wikipedia (Modellfoto, nicht das konkrete Auto).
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

Sie zeigt Fahrzeugfoto, Fahrzeug, Zeitraum („Morgen, 09:00–14:00“, „Läuft jetzt“ während der Buchung), Station, Bemerkung, eine Karte mit dem Standort und bis zu drei weitere Buchungen. Ein Klick auf den Text öffnet den Sensor.

| Option | Standard | Bedeutung |
|---|---|---|
| `entity` | – | Sensor „Nächste Buchung“ (Pflicht) |
| `show_map` | `true` | Standortkarte anzeigen |
| `map_zoom` | `15` | Zoomstufe der Karte |
| `show_upcoming` | `true` | weitere Buchungen auflisten |
| `hide_when_empty` | `false` | Karte ausblenden, wenn nichts ansteht |
| `tracker` | automatisch | Device-Tracker der Station, nur nötig, wenn die automatische Suche nichts findet |

Für das Wallpanel kannst du `hide_when_empty: true` setzen oder die Karte in eine *Bedingte Karte* auf `sensor.teilauto_anstehende_buchungen` legen.

## Symbol der Integration

Das Symbol und Logo liegen im Ordner `custom_components/teilauto_bookings/brand/` (eigene Gestaltung, nicht das teilAuto-Logo). Aktuelle Home-Assistant-Versionen zeigen sie direkt aus dem Ordner an. Nach dem ersten Einspielen Home Assistant neu starten und den Browser-Cache leeren (Strg+F5).

## Grenzen

- Poolfahrzeuge werden von teilAuto erst kurz vor Beginn konkret zugeteilt; das Kennzeichen kann sich ändern.
- Das Foto ist ein Wikipedia-Modellbild, die Trefferqualität schwankt. Dafür gibt es die eigenen Fotos.
- Funktioniert nur mit den heutigen Mailformaten. Ändert teilAuto den Text, muss der Parser angepasst werden. Bitte ein Issue mit einer anonymisierten Beispielmail eröffnen.

## Entwicklung

Der Parser (`booking_parser.py`) hat keine Home-Assistant-Abhängigkeit: `pip install pytest && pytest`. Die Karte (`frontend/teilauto-booking-card.js`) kommt ohne Build-Schritt aus. Versionsnummern in `manifest.json`, `const.py` und der Karte müssen übereinstimmen (wird getestet).

Lizenz: MIT
