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
    AWAY_PRESETS,
    CONF_AWAY_DELAY_MIN,
    CONF_AWAY_PRESET,
    CONF_BATTERY_THRESHOLD,
    CONF_COMFORT_TEMP_C,
    CONF_FORECAST_HORIZON_DAYS,
    CONF_FROST_TEMP_C,
    CONF_MAX_TEMP_C,
    CONF_NOTIFY_SERVICE,
    CONF_PREHEAT_ENABLED,
    CONF_PREHEAT_LEAD_MIN,
    CONF_PREHEAT_LEAD_PER_DEGREE,
    CONF_PREHEAT_MAX_LEAD_MIN,
    CONF_PREHEAT_REF_OUTDOOR_C,
    CONF_PRESENCE_ENTITY,
    CONF_RETURN_TIME_ENTITY,
    CONF_RSSI_THRESHOLD,
    CONF_SCAN_INTERVAL_MIN,
    CONF_TREND_MIN_SAMPLES,
    CONF_TREND_MIN_SPAN_DAYS,
    CONF_TREND_RETENTION_DAYS,
    CONF_WEATHER_ENTITY,
    CONF_WINDOW_DROP_C,
    CONF_WINDOW_ENABLED,
    CONF_WINDOW_MINUTES,
    CONF_WINDOW_REQUIRE_HEATING,
    DEFAULT_AWAY_DELAY_MIN,
    DEFAULT_AWAY_PRESET,
    DEFAULT_BATTERY_THRESHOLD,
    DEFAULT_COMFORT_TEMP_C,
    DEFAULT_FORECAST_HORIZON_DAYS,
    DEFAULT_FROST_TEMP_C,
    DEFAULT_MAX_TEMP_C,
    DEFAULT_NOTIFY_SERVICE,
    DEFAULT_PREHEAT_ENABLED,
    DEFAULT_PREHEAT_LEAD_MIN,
    DEFAULT_PREHEAT_LEAD_PER_DEGREE,
    DEFAULT_PREHEAT_MAX_LEAD_MIN,
    DEFAULT_PREHEAT_REF_OUTDOOR_C,
    DEFAULT_RSSI_THRESHOLD,
    DEFAULT_SCAN_INTERVAL_MIN,
    DEFAULT_TREND_MIN_SAMPLES,
    DEFAULT_TREND_MIN_SPAN_DAYS,
    DEFAULT_TREND_RETENTION_DAYS,
    DEFAULT_WINDOW_DROP_C,
    DEFAULT_WINDOW_ENABLED,
    DEFAULT_WINDOW_MINUTES,
    DEFAULT_WINDOW_REQUIRE_HEATING,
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


# Optional text/entity options: clearing one in the form must delete
# the stored value, never resurrect it on the next save.
OPTIONAL_TEXT_OPTIONS = (
    CONF_NOTIFY_SERVICE,
    CONF_PRESENCE_ENTITY,
    CONF_WEATHER_ENTITY,
    CONF_RETURN_TIME_ENTITY,
)


def _number(minimum, maximum, step=1, unit=None):
    config = selector.NumberSelectorConfig(
        min=minimum,
        max=maximum,
        step=step,
        mode=selector.NumberSelectorMode.BOX,
    )
    if unit is not None:
        # unit_of_measurement=None fails HA's selector config schema
        # (expects a string) and the whole options flow returns
        # 400 Bad Request; omit the key when there is no unit.
        config["unit_of_measurement"] = unit
    return selector.NumberSelector(config)


class CaleffiOptionsFlow(OptionsFlow):
    """Options: polling, alerts, trends, window, away/pre-heat."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        self._entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        if user_input is not None:
            data = dict(self._entry.options)
            data.update(user_input)
            for key in OPTIONAL_TEXT_OPTIONS:
                data[key] = str(user_input.get(key) or "").strip()
            return self.async_create_entry(title="", data=data)
        options = self._entry.options

        def req(key, default):
            return vol.Required(key, default=options.get(key, default))

        def opt(key, default=""):
            return vol.Optional(key, default=options.get(key, default))

        def opt_entity(key):
            # An EntitySelector rejects "" as an invalid entity ID, so an
            # empty default makes HA fail to load the whole options flow
            # (400 Bad Request). Pre-fill with a suggested value only when
            # an entity is actually stored; clearing stays possible.
            current = options.get(key)
            if current:
                return vol.Optional(
                    key, description={"suggested_value": current}
                )
            return vol.Optional(key)

        schema = vol.Schema(
            {
                req(CONF_SCAN_INTERVAL_MIN, DEFAULT_SCAN_INTERVAL_MIN): _number(1, 120, unit="min"),
                req(CONF_BATTERY_THRESHOLD, DEFAULT_BATTERY_THRESHOLD): _number(0, 100, unit="%"),
                req(CONF_RSSI_THRESHOLD, DEFAULT_RSSI_THRESHOLD): _number(0, 150),
                opt(CONF_NOTIFY_SERVICE, DEFAULT_NOTIFY_SERVICE): selector.TextSelector(),
                # Trend forecast
                req(CONF_FORECAST_HORIZON_DAYS, DEFAULT_FORECAST_HORIZON_DAYS): _number(1, 365, unit="d"),
                req(CONF_TREND_MIN_SPAN_DAYS, DEFAULT_TREND_MIN_SPAN_DAYS): _number(1, 90, unit="d"),
                req(CONF_TREND_MIN_SAMPLES, DEFAULT_TREND_MIN_SAMPLES): _number(3, 50),
                req(CONF_TREND_RETENTION_DAYS, DEFAULT_TREND_RETENTION_DAYS): _number(30, 730, unit="d"),
                # Open-window detection
                req(CONF_WINDOW_ENABLED, DEFAULT_WINDOW_ENABLED): selector.BooleanSelector(),
                req(CONF_WINDOW_DROP_C, DEFAULT_WINDOW_DROP_C): _number(0.5, 5, step=0.1, unit="°C"),
                req(CONF_WINDOW_MINUTES, DEFAULT_WINDOW_MINUTES): _number(5, 60, unit="min"),
                req(CONF_WINDOW_REQUIRE_HEATING, DEFAULT_WINDOW_REQUIRE_HEATING): selector.BooleanSelector(),
                # Away / pre-heat (off by default, entities user-chosen)
                req(CONF_PREHEAT_ENABLED, DEFAULT_PREHEAT_ENABLED): selector.BooleanSelector(),
                opt_entity(CONF_PRESENCE_ENTITY): selector.EntitySelector(
                    selector.EntitySelectorConfig(
                        domain=["person", "device_tracker", "binary_sensor", "input_boolean", "group"]
                    )
                ),
                opt_entity(CONF_WEATHER_ENTITY): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain=["weather", "sensor"])
                ),
                opt_entity(CONF_RETURN_TIME_ENTITY): selector.EntitySelector(
                    selector.EntitySelectorConfig(
                        domain=["input_datetime", "sensor", "datetime"]
                    )
                ),
                req(CONF_AWAY_DELAY_MIN, DEFAULT_AWAY_DELAY_MIN): _number(0, 720, unit="min"),
                req(CONF_AWAY_PRESET, DEFAULT_AWAY_PRESET): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=AWAY_PRESETS,
                        mode=selector.SelectSelectorMode.DROPDOWN,
                        translation_key="away_preset",
                    )
                ),
                req(CONF_PREHEAT_LEAD_MIN, DEFAULT_PREHEAT_LEAD_MIN): _number(0, 360, unit="min"),
                req(CONF_PREHEAT_LEAD_PER_DEGREE, DEFAULT_PREHEAT_LEAD_PER_DEGREE): _number(0, 60, step=0.5, unit="min/°C"),
                req(CONF_PREHEAT_REF_OUTDOOR_C, DEFAULT_PREHEAT_REF_OUTDOOR_C): _number(-10, 25, step=0.5, unit="°C"),
                req(CONF_PREHEAT_MAX_LEAD_MIN, DEFAULT_PREHEAT_MAX_LEAD_MIN): _number(0, 720, unit="min"),
                req(CONF_COMFORT_TEMP_C, DEFAULT_COMFORT_TEMP_C): _number(0, 30, step=0.5, unit="°C"),
                req(CONF_MAX_TEMP_C, DEFAULT_MAX_TEMP_C): _number(10, 30, step=0.5, unit="°C"),
                req(CONF_FROST_TEMP_C, DEFAULT_FROST_TEMP_C): _number(1, 15, step=0.5, unit="°C"),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
