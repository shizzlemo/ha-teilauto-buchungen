"""Device-Tracker: Station der nächsten Buchung, damit die Karte sie anzeigen kann."""
from __future__ import annotations

from homeassistant.components.device_tracker import SourceType, TrackerEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import TeilautoConfigEntry, TeilautoCoordinator
from .entity import TeilautoEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: TeilautoConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([StationTracker(entry.runtime_data)])


class StationTracker(TeilautoEntity, TrackerEntity):
    """Feste Stationsposition (kein Live-GPS des Fahrzeugs)."""

    _attr_source_type = SourceType.GPS
    _attr_location_accuracy = 100

    def __init__(self, coordinator: TeilautoCoordinator) -> None:
        super().__init__(coordinator, "station")

    @property
    def latitude(self) -> float | None:
        return self._next["latitude"] if self._next else None

    @property
    def longitude(self) -> float | None:
        return self._next["longitude"] if self._next else None

    @property
    def entity_picture(self) -> str | None:
        return self._next["photo"] if self._next else None
