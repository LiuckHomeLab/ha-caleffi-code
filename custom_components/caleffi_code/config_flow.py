"""Config flow for Caleffi CODE."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import (
    CaleffiAuthError,
    CaleffiClient,
    CaleffiConnectionError,
    CaleffiTlsError,
)
_LOGGER = logging.getLogger(__name__)

from .const import (
    CONF_BATTERY_THRESHOLD,
    CONF_NOTIFY_SERVICE,
    CONF_RSSI_THRESHOLD,
    CONF_SCAN_INTERVAL_MIN,
    DEFAULT_BATTERY_THRESHOLD,
    DEFAULT_NOTIFY_SERVICE,
    DEFAULT_RSSI_THRESHOLD,
    DEFAULT_SCAN_INTERVAL_MIN,
    DOMAIN,
)


class CaleffiConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Caleffi CODE."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        errors: dict[str, str] = {}
        if user_input is not None:
            email = user_input[CONF_EMAIL].strip().lower()
            await self.async_set_unique_id(email)
            self._abort_if_unique_id_configured()
            client = CaleffiClient(
                async_get_clientsession(self.hass),
                email,
                user_input[CONF_PASSWORD],
            )
            try:
                await client.login()
                gateways = await client.async_get_gateways()
            except CaleffiAuthError:
                errors["base"] = "invalid_auth"
            except CaleffiTlsError:
                errors["base"] = "tls_error"
            except CaleffiConnectionError:
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Caleffi CODE config flow failed")
                errors["base"] = "unknown"
            else:
                if not gateways:
                    errors["base"] = "no_gateways"
                else:
                    return self.async_create_entry(
                        title=f"Caleffi CODE ({email})",
                        data={
                            CONF_EMAIL: email,
                            CONF_PASSWORD: user_input[CONF_PASSWORD],
                        },
                    )
        schema = vol.Schema(
            {
                vol.Required(CONF_EMAIL): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.EMAIL)
                ),
                vol.Required(CONF_PASSWORD): selector.TextSelector(
                    selector.TextSelectorConfig(
                        type=selector.TextSelectorType.PASSWORD
                    )
                ),
            }
        )
        return self.async_show_form(
            step_id="user", data_schema=schema, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return CaleffiOptionsFlow(config_entry)


class CaleffiOptionsFlow(OptionsFlow):
    """Options: polling interval and battery/RSSI alert thresholds."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        self._entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        if user_input is not None:
            # Complete options copy: an explicitly cleared notify
            # service stays cleared instead of resurrecting later.
            data = dict(self._entry.options)
            data.update(user_input)
            data[CONF_NOTIFY_SERVICE] = str(
                user_input.get(CONF_NOTIFY_SERVICE) or ""
            ).strip()
            return self.async_create_entry(title="", data=data)
        options = self._entry.options
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SCAN_INTERVAL_MIN,
                    default=options.get(
                        CONF_SCAN_INTERVAL_MIN, DEFAULT_SCAN_INTERVAL_MIN
                    ),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=1, max=120, step=1, mode=selector.NumberSelectorMode.BOX
                    )
                ),
                vol.Required(
                    CONF_BATTERY_THRESHOLD,
                    default=options.get(
                        CONF_BATTERY_THRESHOLD, DEFAULT_BATTERY_THRESHOLD
                    ),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0,
                        max=100,
                        step=1,
                        mode=selector.NumberSelectorMode.BOX,
                        unit_of_measurement="%",
                    )
                ),
                vol.Required(
                    CONF_RSSI_THRESHOLD,
                    default=options.get(
                        CONF_RSSI_THRESHOLD, DEFAULT_RSSI_THRESHOLD
                    ),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0,
                        max=150,
                        step=1,
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                vol.Optional(
                    CONF_NOTIFY_SERVICE,
                    default=options.get(
                        CONF_NOTIFY_SERVICE, DEFAULT_NOTIFY_SERVICE
                    ),
                ): selector.TextSelector(),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
