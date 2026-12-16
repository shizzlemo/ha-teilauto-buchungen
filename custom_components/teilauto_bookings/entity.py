"""Gemeinsame Basisklasse."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import TeilautoCoordinator


class TeilautoEntity(CoordinatorEntity[TeilautoCoordinator]):
    """Basis für alle Entitäten dieser Integration."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: TeilautoCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name="teilAuto",
            manufacturer="teilAuto eG",
        )

    @property
    def _next(self) -> dict | None:
        return (self.coordinator.data or {}).get("next")
