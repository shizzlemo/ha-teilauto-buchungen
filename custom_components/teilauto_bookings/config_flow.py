"""Einrichtung und Optionen."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_BUFFER_HOURS,
    CONF_CALENDARS,
    CONF_FOLDER,
    CONF_GEOCODE,
    CONF_HISTORY_DAYS,
    CONF_HOME_CITY,
    CONF_LOOKAHEAD_DAYS,
    CONF_NOTIFY_SERVICES,
    CONF_PHOTO_OVERRIDES,
    CONF_PHOTOS,
    CONF_SCAN_INTERVAL,
    CONF_STATIONS,
    CONF_STRICT_AUTH,
    DEFAULT_BUFFER_HOURS,
    DEFAULT_FOLDER,
    DEFAULT_HISTORY_DAYS,
    DEFAULT_HOST,
    DEFAULT_LOOKAHEAD_DAYS,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .imap_client import ImapAuthError, ImapConnectError, test_connection

_PASSWORD = selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD))
_MULTILINE = selector.TextSelector(selector.TextSelectorConfig(multiline=True))


def _notify_options(hass: Any, current: list[str]) -> list[selector.SelectOptionDict]:
    """Alle vorhandenen Benachrichtigungsdienste als Auswahlliste (Handys zuerst)."""
    skip = {"send_message", "persistent_notification", "notify"}
    names = set(hass.services.async_services().get("notify", {})) - skip
    names |= {c for c in current if c}  # bereits gespeicherte Werte nicht verlieren
    def label(name: str) -> str:
        if name.startswith("mobile_app_"):
            return f"📱 {name.removeprefix('mobile_app_').replace('_', ' ').title()} ({name})"
        return name
    ordered = sorted(names, key=lambda n: (not n.startswith("mobile_app_"), n))
    return [selector.SelectOptionDict(value=n, label=label(n)) for n in ordered]


class TeilautoConfigFlow(ConfigFlow, domain=DOMAIN):
    """Einrichtungsdialog."""

    VERSION = 1

    async def _validate(self, data: Mapping[str, Any]) -> str | None:
        try:
            await self.hass.async_add_executor_job(
                test_connection,
                data[CONF_HOST],
                int(data[CONF_PORT]),
                data[CONF_USERNAME],
                data[CONF_PASSWORD],
                data[CONF_FOLDER],
            )
        except ImapAuthError:
            return "invalid_auth"
        except (ImapConnectError, OSError, TimeoutError):
            return "cannot_connect"
        return None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input[CONF_PORT] = int(user_input[CONF_PORT])
            await self.async_set_unique_id(f"{user_input[CONF_USERNAME]}@{user_input[CONF_HOST]}".lower())
            self._abort_if_unique_id_configured()
            error = await self._validate(user_input)
            if error is None:
                return self.async_create_entry(title=f"teilAuto ({user_input[CONF_USERNAME]})", data=user_input)
            errors["base"] = error
        defaults = user_input or {}
        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, DEFAULT_HOST)): str,
                vol.Required(CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)): vol.Coerce(int),
                vol.Required(CONF_USERNAME, default=defaults.get(CONF_USERNAME, "")): str,
                vol.Required(CONF_PASSWORD): _PASSWORD,
                vol.Required(CONF_FOLDER, default=defaults.get(CONF_FOLDER, DEFAULT_FOLDER)): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            data = {**entry.data, CONF_PASSWORD: user_input[CONF_PASSWORD]}
            error = await self._validate(data)
            if error is None:
                return self.async_update_reload_and_abort(entry, data_updates={CONF_PASSWORD: user_input[CONF_PASSWORD]})
            errors["base"] = error
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): _PASSWORD}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: Any) -> TeilautoOptionsFlow:
        return TeilautoOptionsFlow()


class TeilautoOptionsFlow(OptionsFlow):
    """Optionen."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        o = self.config_entry.options
        raw = o.get(CONF_NOTIFY_SERVICES, [])
        if isinstance(raw, str):  # alte Version: kommagetrennter Text
            raw = raw.replace("\n", ",").split(",")
        current = [str(x).strip().removeprefix("notify.") for x in raw if str(x).strip()]
        schema = vol.Schema(
            {
                vol.Required(CONF_SCAN_INTERVAL, default=o.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)): selector.NumberSelector(
                    selector.NumberSelectorConfig(min=5, max=240, step=5, unit_of_measurement="min", mode=selector.NumberSelectorMode.BOX)
                ),
                vol.Required(CONF_HISTORY_DAYS, default=o.get(CONF_HISTORY_DAYS, DEFAULT_HISTORY_DAYS)): selector.NumberSelector(
                    selector.NumberSelectorConfig(min=14, max=365, step=1, unit_of_measurement="d", mode=selector.NumberSelectorMode.BOX)
                ),
                vol.Required(CONF_STRICT_AUTH, default=o.get(CONF_STRICT_AUTH, True)): bool,
                vol.Required(CONF_PHOTOS, default=o.get(CONF_PHOTOS, True)): bool,
                vol.Required(CONF_GEOCODE, default=o.get(CONF_GEOCODE, True)): bool,
                vol.Optional(CONF_STATIONS, default=o.get(CONF_STATIONS, "")): _MULTILINE,
                vol.Optional(CONF_PHOTO_OVERRIDES, default=o.get(CONF_PHOTO_OVERRIDES, "")): _MULTILINE,
                vol.Optional(CONF_CALENDARS, default=o.get(CONF_CALENDARS, [])): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="calendar", multiple=True)
                ),
                vol.Required(CONF_LOOKAHEAD_DAYS, default=o.get(CONF_LOOKAHEAD_DAYS, DEFAULT_LOOKAHEAD_DAYS)): selector.NumberSelector(
                    selector.NumberSelectorConfig(min=1, max=365, step=1, unit_of_measurement="d", mode=selector.NumberSelectorMode.BOX)
                ),
                vol.Required(CONF_BUFFER_HOURS, default=o.get(CONF_BUFFER_HOURS, DEFAULT_BUFFER_HOURS)): selector.NumberSelector(
                    selector.NumberSelectorConfig(min=0, max=12, step=0.5, unit_of_measurement="h", mode=selector.NumberSelectorMode.BOX)
                ),
                vol.Optional(CONF_NOTIFY_SERVICES, default=current): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=_notify_options(self.hass, current),
                        multiple=True,
                        custom_value=True,
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Optional(CONF_HOME_CITY, default=o.get(CONF_HOME_CITY, "")): str,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
