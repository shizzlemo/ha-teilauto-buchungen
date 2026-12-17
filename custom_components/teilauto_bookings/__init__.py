"""teilAuto Buchungen: Carsharing-Buchungen aus Bestätigungsmails in Home Assistant."""
from __future__ import annotations

from pathlib import Path

import voluptuous as vol

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .const import CARD_FILE, CARD_URL_BASE, DOMAIN, PHOTO_URL_BASE, STORE_VERSION, VERSION
from .coordinator import TeilautoConfigEntry, TeilautoCoordinator, photo_dir
from .enrich import diagnose_photo

PLATFORMS = [Platform.SENSOR, Platform.IMAGE, Platform.DEVICE_TRACKER]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Stellt die mitgelieferte Dashboard-Karte bereit (einmal pro Start)."""
    folder = photo_dir(hass)
    await hass.async_add_executor_job(lambda: folder.mkdir(parents=True, exist_ok=True))
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(CARD_URL_BASE, str(Path(__file__).parent / "frontend"), False),
            StaticPathConfig(PHOTO_URL_BASE, str(folder), True),
        ]
    )

    async def _clear_cache(call: ServiceCall) -> None:
        for entry in hass.config_entries.async_entries(DOMAIN):
            if entry.state is ConfigEntryState.LOADED:
                await entry.runtime_data.async_clear_caches()

    async def _test_photo(call: ServiceCall) -> dict:
        report = await diagnose_photo(async_get_clientsession(hass), str(call.data["model"]))
        folder = photo_dir(hass)

        def _listing() -> list[dict]:
            if not folder.is_dir():
                return []
            return [{"datei": f.name, "bytes": f.stat().st_size} for f in sorted(folder.iterdir()) if f.is_file()][:20]

        report["lokaler_ordner"] = {"url": PHOTO_URL_BASE, "dateien": await hass.async_add_executor_job(_listing)}
        return report

    hass.services.async_register(DOMAIN, "clear_cache", _clear_cache)
    hass.services.async_register(
        DOMAIN, "test_photo", _test_photo, schema=vol.Schema({vol.Required("model"): cv.string}), supports_response=SupportsResponse.ONLY
    )
    add_extra_js_url(hass, f"{CARD_URL_BASE}/{CARD_FILE}?v={VERSION}")
    return True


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
