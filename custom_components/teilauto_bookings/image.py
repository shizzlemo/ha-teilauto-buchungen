"""Bild-Entität: Foto des Fahrzeugs der nächsten Buchung."""
from __future__ import annotations

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import TeilautoConfigEntry, TeilautoCoordinator
from .entity import TeilautoEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: TeilautoConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([NextBookingImage(hass, entry.runtime_data)])


class NextBookingImage(TeilautoEntity, ImageEntity):
    """Modellfoto der nächsten Buchung."""

    def __init__(self, hass: HomeAssistant, coordinator: TeilautoCoordinator) -> None:
        TeilautoEntity.__init__(self, coordinator, "next_booking_photo")
        ImageEntity.__init__(self, hass)
        self._attr_image_url = self._current_url()
        self._attr_image_last_updated = dt_util.utcnow()

    def _current_url(self) -> str | None:
        return self._next["photo"] if self._next else None

    @callback
    def _handle_coordinator_update(self) -> None:
        url = self._current_url()
        if url != self._attr_image_url:
            self._attr_image_url = url
            self._attr_image_last_updated = dt_util.utcnow()
        super()._handle_coordinator_update()
