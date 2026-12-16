"""teilAuto Buchungen: Carsharing-Buchungen aus Bestätigungsmails in Home Assistant."""
from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import DOMAIN, STORE_VERSION
from .coordinator import TeilautoConfigEntry, TeilautoCoordinator

PLATFORMS = [Platform.SENSOR, Platform.IMAGE, Platform.DEVICE_TRACKER]


async def async_setup_entry(hass: HomeAssistant, entry: TeilautoConfigEntry) -> bool:
    coordinator = TeilautoCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: TeilautoConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: TeilautoConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: TeilautoConfigEntry) -> None:
    from homeassistant.helpers.storage import Store

    await Store(hass, STORE_VERSION, f"{DOMAIN}.{entry.entry_id}").async_remove()
