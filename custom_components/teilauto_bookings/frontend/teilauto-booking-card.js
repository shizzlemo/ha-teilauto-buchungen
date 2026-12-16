/* teilAuto Buchungen – Dashboard-Karte (Teil der Integration teilauto_bookings)
 *
 * Konfiguration:
 *   type: custom:teilauto-booking-card
 *   entity: sensor.teilauto_nachste_buchung   # Pflicht
 *   show_map: true                            # Karte mit Station anzeigen
 *   map_zoom: 15
 *   show_upcoming: true                       # weitere Buchungen auflisten
 *   hide_when_empty: false                    # Karte ausblenden, wenn nichts ansteht
 *   maps_button: true                         # Button „Route“ (öffnet Karten-App)
 *   maps_provider: google                     # google | apple | osm
 *   tracker: device_tracker.…                 # optional, sonst automatisch gefunden
 */
const CARD_VERSION = "0.3.1";
const DEFAULTS = { show_map: true, map_zoom: 15, show_upcoming: true, hide_when_empty: false, maps_button: true, maps_provider: "google" };

const STRINGS = {
  de: { today: "Heute", tomorrow: "Morgen", active: "Läuft jetzt", none: "Keine anstehende Buchung.", more: "Weitere Buchungen", missing: "Entität nicht gefunden: ", route: { google: "Route in Google Maps", apple: "Route in Apple Karten", osm: "Route in OpenStreetMap" } },
  en: { today: "Today", tomorrow: "Tomorrow", active: "Active now", none: "No upcoming booking.", more: "Further bookings", missing: "Entity not found: ", route: { google: "Directions in Google Maps", apple: "Directions in Apple Maps", osm: "Directions in OpenStreetMap" } },
};

function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") el.className = value;
    else if (key === "text") el.textContent = value;
    else el.setAttribute(key, value);
  }
  for (const child of children) if (child) el.append(child);
  return el;
}

function safeUrl(url) {
  return typeof url === "string" && (url.startsWith("https://") || url.startsWith("/")) ? url : null;
}

const CSS = `
  :host { display: block; }
  ha-card { overflow: hidden; cursor: default; }
  .photo { width: 100%; height: 170px; object-fit: cover; display: block; background: var(--secondary-background-color); }
  .body { padding: 16px; cursor: pointer; }
  .vehicle { font-size: 1.25em; font-weight: 500; color: var(--primary-text-color); }
  .when { margin-top: 4px; color: var(--primary-text-color); }
  .where, .remark { margin-top: 2px; color: var(--secondary-text-color); font-size: 0.9em; }
  .chip { display: inline-block; margin-left: 8px; padding: 1px 8px; border-radius: 10px; font-size: 0.75em;
          background: var(--primary-color); color: var(--text-primary-color, #fff); vertical-align: middle; }
  .actions { padding: 0 16px 14px; }
  .route { display: inline-block; padding: 7px 14px; border-radius: 18px; text-decoration: none; font-size: 0.9em;
           background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .placeholder { display: flex; align-items: center; justify-content: center; height: 110px; color: var(--secondary-text-color); --mdc-icon-size: 56px; }
  .map { min-height: 0; }
  .upcoming { padding: 8px 16px 14px; border-top: 1px solid var(--divider-color); }
  .upcoming .title { font-size: 0.8em; color: var(--secondary-text-color); margin-bottom: 4px; }
  .upcoming .row { font-size: 0.9em; color: var(--primary-text-color); padding: 2px 0; }
  .upcoming .row span { color: var(--secondary-text-color); }
  .empty { padding: 16px; color: var(--secondary-text-color); }
  .error { padding: 16px; color: var(--error-color); }
`;

class TeilautoBookingCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = null;
    this._hass = null;
    this._lastState = undefined;
    this._map = null;
    this._mapTracker = null;
    this._mapContainer = null;
    this._timer = null;
  }

  static getStubConfig(hass, entities) {
    const entity = (entities || []).find((e) => e.startsWith("sensor.") && e.includes("teilauto")) || "sensor.teilauto_nachste_buchung";
    return { entity };
  }

  setConfig(config) {
    if (!config || !config.entity) throw new Error("Bitte 'entity' angeben (Sensor „Nächste Buchung“).");
    this._config = { ...DEFAULTS, ...config };
    this._map = null;
    this._mapTracker = null;
    this._render(true);
  }

  set hass(hass) {
    this._hass = hass;
    this._render(false);
  }

  connectedCallback() {
    // Relative Angaben („Heute“, „Läuft jetzt“) minütlich aktualisieren.
    this._timer = setInterval(() => this._render(true), 60000);
  }

  disconnectedCallback() {
    clearInterval(this._timer);
    this._timer = null;
  }

  getCardSize() {
    return this._config && this._config.show_map ? 7 : 3;
  }

  _fmt(options) {
    const lang = this._hass.locale?.language || this._hass.language || "de";
    return new Intl.DateTimeFormat(lang, { timeZone: this._hass.config?.time_zone, ...options });
  }

  _dayKey(date) {
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: this._hass.config?.time_zone, year: "numeric", month: "2-digit", day: "2-digit",
    }).format(date);
    return parts; // YYYY-MM-DD
  }

  _dayDiff(date, now) {
    const a = this._dayKey(date).split("-").map(Number);
    const b = this._dayKey(now).split("-").map(Number);
    return Math.round((Date.UTC(a[0], a[1] - 1, a[2]) - Date.UTC(b[0], b[1] - 1, b[2])) / 86400000);
  }

  _dayLabel(date, now, T) {
    const diff = this._dayDiff(date, now);
    if (diff === 0) return T.today;
    if (diff === 1) return T.tomorrow;
    return this._fmt({ weekday: "short", day: "2-digit", month: "2-digit" }).format(date);
  }

  _time(date) {
    return this._fmt({ hour: "2-digit", minute: "2-digit" }).format(date);
  }

  _range(start, end, now, T) {
    if (!end || isNaN(end)) return `${this._dayLabel(start, now, T)}, ${this._time(start)}`;
    if (this._dayDiff(start, end) === 0) {
      return `${this._dayLabel(start, now, T)}, ${this._time(start)}–${this._time(end)}`;
    }
    return `${this._dayLabel(start, now, T)}, ${this._time(start)} – ${this._dayLabel(end, now, T)}, ${this._time(end)}`;
  }

  _routeUrl(a) {
    const hasPos = a.latitude != null && a.longitude != null;
    const provider = this._config.maps_provider;
    if (provider === "osm") {
      return hasPos ? `https://www.openstreetmap.org/directions?engine=fossgis_osrm_car&route=%3B${a.latitude}%2C${a.longitude}` : null;
    }
    const dest = hasPos ? `${a.latitude},${a.longitude}` : a.location ? encodeURIComponent(a.location) : null;
    if (!dest) return null;
    if (provider === "apple") return `https://maps.apple.com/?daddr=${dest}&dirflg=d`;
    return `https://www.google.com/maps/dir/?api=1&destination=${dest}&travelmode=driving`;
  }

  _findTracker() {
    if (this._config.tracker) return this._config.tracker;
    const entities = this._hass.entities || {};
    const me = entities[this._config.entity];
    if (me && me.device_id) {
      for (const [id, entry] of Object.entries(entities)) {
        if (entry.device_id === me.device_id && id.startsWith("device_tracker.")) return id;
      }
    }
    return null;
  }

  async _attachMap(container, tracker) {
    try {
      if (!this._map || this._mapTracker !== tracker) {
        const helpers = await window.loadCardHelpers();
        this._map = helpers.createCardElement({
          type: "map",
          entities: [tracker],
          default_zoom: Number(this._config.map_zoom) || 15,
          aspect_ratio: "16x9",
        });
        this._mapTracker = tracker;
      }
      this._map.hass = this._hass;
      if (this._mapContainer === container) container.append(this._map);
    } catch (err) {
      console.warn("teilauto-booking-card: Karte konnte nicht erstellt werden", err);
    }
  }

  _render(force) {
    if (!this._config || !this._hass) return;
    const stateObj = this._hass.states[this._config.entity];
    if (!force && stateObj === this._lastState) {
      if (this._map) this._map.hass = this._hass;
      return;
    }
    this._lastState = stateObj;

    const lang = this._hass.locale?.language || this._hass.language || "de";
    const T = lang.startsWith("de") ? STRINGS.de : STRINGS.en;
    const root = this.shadowRoot;
    root.replaceChildren(h("style", { text: CSS }));
    const card = h("ha-card");
    root.append(card);

    if (!stateObj) {
      this.style.display = "";
      card.append(h("div", { class: "error", text: T.missing + this._config.entity }));
      return;
    }

    const start = ["unknown", "unavailable"].includes(stateObj.state) ? null : new Date(stateObj.state);
    if (!start || isNaN(start)) {
      const hide = this._config.hide_when_empty;
      this.style.display = hide ? "none" : "";
      if (!hide) card.append(h("div", { class: "empty", text: T.none }));
      return;
    }
    this.style.display = "";

    const a = stateObj.attributes || {};
    const now = new Date();
    const end = a.end ? new Date(a.end) : null;

    const photo = safeUrl(a.photo);
    const placeholder = () => h("div", { class: "photo placeholder" }, h("ha-icon", { icon: "mdi:car" }));
    if (photo) {
      const img = h("img", { class: "photo", src: photo, alt: a.vehicle || "", referrerpolicy: "no-referrer" });
      img.addEventListener("error", () => img.replaceWith(placeholder()));
      card.append(img);
    } else {
      card.append(placeholder());
    }

    const active = end && now >= start && now <= end;
    const vehicle = h("div", { class: "vehicle", text: a.vehicle || "" });
    if (active) vehicle.append(h("span", { class: "chip", text: T.active }));
    const body = h("div", { class: "body" }, vehicle, h("div", { class: "when", text: this._range(start, end, now, T) }));
    if (a.location) body.append(h("div", { class: "where", text: a.location }));
    if (a.remark) body.append(h("div", { class: "remark", text: a.remark }));
    body.addEventListener("click", () =>
      this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: this._config.entity }, bubbles: true, composed: true })));
    card.append(body);

    if (this._config.maps_button) {
      const url = this._routeUrl(a);
      if (url) {
        const provider = ["apple", "osm"].includes(this._config.maps_provider) ? this._config.maps_provider : "google";
        card.append(h("div", { class: "actions" }, h("a", { class: "route", href: url, target: "_blank", rel: "noopener noreferrer", text: T.route[provider] })));
      }
    }

    if (this._config.show_map && a.latitude != null && a.longitude != null) {
      const tracker = this._findTracker();
      if (tracker) {
        const container = h("div", { class: "map" });
        this._mapContainer = container;
        card.append(container);
        this._attachMap(container, tracker);
      }
    }

    const others = Array.isArray(a.bookings) ? a.bookings.slice(1, 4) : [];
    if (this._config.show_upcoming && others.length) {
      const box = h("div", { class: "upcoming" }, h("div", { class: "title", text: T.more }));
      for (const b of others) {
        const s = new Date(b.start);
        if (isNaN(s)) continue;
        const row = h("div", { class: "row" }, document.createTextNode(`${this._dayLabel(s, now, T)}, ${this._time(s)} `), h("span", { text: `· ${b.vehicle || ""}` }));
        box.append(row);
      }
      card.append(box);
    }
  }
}

if (!customElements.get("teilauto-booking-card")) {
  customElements.define("teilauto-booking-card", TeilautoBookingCard);
}
window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "teilauto-booking-card")) {
  window.customCards.push({
    type: "teilauto-booking-card",
    name: "teilAuto Buchung",
    description: "Nächste teilAuto-Buchung mit Fahrzeugfoto, Zeitraum, Station und Karte.",
    preview: false,
  });
}
console.info(`%c TEILAUTO-BOOKING-CARD %c ${CARD_VERSION} `, "color:white;background:#0a7;font-weight:700", "color:#0a7");
