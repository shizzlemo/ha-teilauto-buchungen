"""Sensoren: nächste Buchung und Anzahl."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import TeilautoConfigEntry, TeilautoCoordinator
from .entity import TeilautoEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: TeilautoConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities([NextBookingSensor(coordinator), UpcomingCountSensor(coordinator), MissingEventsSensor(coordinator)])


def _public(booking: dict[str, Any]) -> dict[str, Any]:
    return {
        "start": booking["start"].isoformat(),
        "end": booking["end"].isoformat(),
        "vehicle": booking["vehicle"],
        "location": booking["location"],
        "remark": booking["remark"],
        "photo": booking["photo"],
        "photo_status": booking["photo_status"],
        "photo_remote": booking["photo_remote"],
        "latitude": booking["latitude"],
        "longitude": booking["longitude"],
    }


class NextBookingSensor(TeilautoEntity, SensorEntity):
    """Beginn der nächsten (oder laufenden) Buchung; Details als Attribute."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _unrecorded_attributes = frozenset({"bookings"})

    def __init__(self, coordinator: TeilautoCoordinator) -> None:
        super().__init__(coordinator, "next_booking")

    @property
    def native_value(self) -> datetime | None:
        return self._next["start"] if self._next else None

    @property
    def entity_picture(self) -> str | None:
        return self._next["photo"] if self._next else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        nxt = self._next
        bookings = (self.coordinator.data or {}).get("bookings", [])
        attrs: dict[str, Any] = {"bookings": [_public(b) for b in bookings]}
        if nxt:
            attrs |= {
                "end": nxt["end"].isoformat(),
                "vehicle": nxt["vehicle"],
                "model": nxt["model"],
                "license_plate": nxt["plate"],
                "location": nxt["location"],
                "remark": nxt["remark"],
                "photo": nxt["photo"],
                "photo_status": nxt["photo_status"],
                "photo_remote": nxt["photo_remote"],
                "latitude": nxt["latitude"],
                "longitude": nxt["longitude"],
            }
        return attrs


class UpcomingCountSensor(TeilautoEntity, SensorEntity):
    """Anzahl anstehender Buchungen."""

    def __init__(self, coordinator: TeilautoCoordinator) -> None:
        super().__init__(coordinator, "upcoming_count")

    @property
    def native_value(self) -> int:
        return len((self.coordinator.data or {}).get("bookings", []))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Diagnose: wie viele Mails gefunden und warum ggf. abgelehnt wurden."""
        return dict((self.coordinator.data or {}).get("stats", {}))


class MissingEventsSensor(TeilautoEntity, SensorEntity):
    """Kalendertermine außerhalb der Heimatstadt ohne teilAuto-Buchung."""

    def __init__(self, coordinator: TeilautoCoordinator) -> None:
        super().__init__(coordinator, "missing_count")

    @property
    def native_value(self) -> int:
        return len((self.coordinator.data or {}).get("missing", []))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data or {}
        return {"events": data.get("missing", []), "pruefung": data.get("calendar_report", {})}
