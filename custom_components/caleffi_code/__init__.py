"""The Caleffi CODE integration."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import CaleffiClient
from .const import DOMAIN, PLATFORMS, SERVICE_COPY_ZONE_SETTINGS
from .coordinator import CaleffiCoordinator

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

COPY_ZONE_SCHEMA = vol.Schema(
    {
        vol.Required("source_zone"): cv.string,
        vol.Required("target_zones"): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional("dry_run", default=True): cv.boolean,
        vol.Optional("include_preset", default=True): cv.boolean,
        vol.Optional("include_setpoint", default=True): cv.boolean,
        vol.Optional("config_entry_id"): cv.string,
    }
)


def _async_register_services(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, SERVICE_COPY_ZONE_SETTINGS):
        return

    async def _copy_zone_settings(call: ServiceCall) -> dict:
        coordinators: dict[str, CaleffiCoordinator] = hass.data.get(DOMAIN, {})
        entry_id = call.data.get("config_entry_id")
        coordinator = (
            coordinators.get(entry_id)
            if entry_id
            else next(iter(coordinators.values()), None)
        )
        if coordinator is None:
            return {
                "ok": False,
                "errori": ["Nessuna configurazione Caleffi CODE attiva"],
                "dry_run": call.data.get("dry_run", True),
                "eseguita": False,
            }
        return await coordinator.async_copy_zone_settings(
            call.data["source_zone"],
            call.data["target_zones"],
            dry_run=call.data.get("dry_run", True),
            include_preset=call.data.get("include_preset", True),
            include_setpoint=call.data.get("include_setpoint", True),
        )

    hass.services.async_register(
        DOMAIN,
        SERVICE_COPY_ZONE_SETTINGS,
        _copy_zone_settings,
        schema=COPY_ZONE_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Caleffi CODE from a config entry."""
    client = CaleffiClient(
        async_get_clientsession(hass),
        entry.data[CONF_EMAIL],
        entry.data[CONF_PASSWORD],
    )
    coordinator = CaleffiCoordinator(hass, entry, client)
    await coordinator.async_load_store()
    await coordinator.async_config_entry_first_refresh()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    _async_register_services(hass)
    await hass.config_entries.async_forward_entry_setups(
        entry, [Platform(p) for p in PLATFORMS]
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(
        entry, [Platform(p) for p in PLATFORMS]
    )
    if unloaded:
        coordinator = hass.data[DOMAIN].pop(entry.entry_id, None)
        if coordinator is not None:
            await coordinator.async_save_store()
        if not hass.data[DOMAIN]:
            hass.services.async_remove(DOMAIN, SERVICE_COPY_ZONE_SETTINGS)
    return unloaded


async def _async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
