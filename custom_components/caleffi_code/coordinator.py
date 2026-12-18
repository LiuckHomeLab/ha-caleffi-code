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
from .const import (
    ALERT_HYSTERESIS,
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
from .state import DeviceAlertTracker, merge_devices, merge_zones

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
        self._alert_tracker = DeviceAlertTracker(ALERT_HYSTERESIS)

    def _option_number(self, key: str, default: float) -> float:
        try:
            return float(self.entry.options.get(key, default))
        except (TypeError, ValueError):
            return float(default)

    async def _async_notify_new_alerts(self, alerts: dict[str, Any]) -> None:
        """One aggregated notification for devices newly in alert."""
        if alerts.get("baseline"):
            return
        lines: list[str] = []
        for entry in alerts.get("new_battery") or []:
            lines.append(
                f"Batteria {entry['dispositivo']}: {entry['valore']:.0f}%"
            )
        for entry in alerts.get("new_rssi") or []:
            lines.append(
                f"Segnale {entry['dispositivo']}: RSSI {entry['valore']:.0f}"
            )
        if not lines:
            return
        service = str(
            self.entry.options.get(CONF_NOTIFY_SERVICE, DEFAULT_NOTIFY_SERVICE)
            or ""
        ).strip()
        if not service:
            return
        domain, dot, name = service.partition(".")
        if not dot or not domain or not name:
            _LOGGER.warning(
                "Servizio notifica Caleffi non valido: %s", service
            )
            return
        try:
            await self.hass.services.async_call(
                domain,
                name,
                {
                    "title": "⚠️ Caleffi: batteria o segnale da controllare",
                    "message": "\n".join(lines),
                },
                blocking=False,
            )
        except Exception:  # noqa: BLE001 - notification must not break polling
            _LOGGER.exception("Notifica avvisi Caleffi non inviata")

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
            alerts = self._alert_tracker.observe(
                devices,
                self._option_number(
                    CONF_BATTERY_THRESHOLD, DEFAULT_BATTERY_THRESHOLD
                ),
                self._option_number(CONF_RSSI_THRESHOLD, DEFAULT_RSSI_THRESHOLD),
            )
            await self._async_notify_new_alerts(alerts)
            return {
                "gateways": gateways,
                "zones": zones,
                "devices": devices,
                "alerts": alerts,
                "complete": complete,
            }
        except CaleffiAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except CaleffiError as err:
            raise UpdateFailed(str(err)) from err
