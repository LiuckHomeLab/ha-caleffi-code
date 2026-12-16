"""Data coordinator for Caleffi CODE."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import CaleffiAuthError, CaleffiClient, CaleffiError
from .const import CONF_SCAN_INTERVAL_MIN, DEFAULT_SCAN_INTERVAL_MIN, DOMAIN
from .state import merge_devices, merge_zones

_LOGGER = logging.getLogger(__name__)


class CaleffiCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Poll all gateways and their zones."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, client: CaleffiClient
    ) -> None:
        minutes = entry.options.get(
            CONF_SCAN_INTERVAL_MIN, DEFAULT_SCAN_INTERVAL_MIN
        )
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(minutes=max(1, int(minutes))),
        )
        self.entry = entry
        self.client = client

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            gateways = await self.client.async_get_gateways()
            zones: dict[str, dict[str, Any]] = {}
            for gateway in gateways:
                for zone in await self.client.async_get_zones(gateway["code_sn"]):
                    zones[f"{zone['code_sn']}_{zone['zone_id']}"] = zone
            for gateway in gateways:
                gateway["quick_fun_value"] = (
                    await self.client.async_get_gateway_quick(gateway["code_sn"])
                )
            if not gateways:
                raise UpdateFailed("Nessun gateway nella risposta Caleffi")
            previous = (self.data or {}).get("zones")
            zones, complete = merge_zones(previous, zones)
            if not complete:
                _LOGGER.debug(
                    "Poll Caleffi parziale: mantengo ultimi valori noti"
                )
            # Battery telemetry per zone device. A failing device
            # endpoint must not break zone data: hold last known.
            devices: dict[str, dict[str, Any]] = {}
            for zone in zones.values():
                try:
                    found = await self.client.async_get_devices(
                        zone["code_sn"], zone["zone_id"], zone.get("name", "")
                    )
                except CaleffiError as err:
                    _LOGGER.debug(
                        "Dispositivi zona %s non letti: %s",
                        zone.get("name"),
                        err,
                    )
                    continue
                for device in found:
                    devices[device["key"]] = device
            devices = merge_devices(
                (self.data or {}).get("devices"), devices
            )
            return {
                "gateways": gateways,
                "zones": zones,
                "devices": devices,
                "complete": complete,
            }
        except CaleffiAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except CaleffiError as err:
            raise UpdateFailed(str(err)) from err
