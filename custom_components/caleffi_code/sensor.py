"""Sensor platform: zone temperature and device batteries."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .api import alarm_bitmask, decode_alarms
from .const import DOMAIN
from .coordinator import CaleffiCoordinator
from .entity import CaleffiZoneEntity, slugify
from .state import battery_object_id, battery_sensor_name


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: CaleffiCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities = [
        CaleffiZoneTemperature(coordinator, key)
        for key in coordinator.data["zones"]
    ]
    entities.append(CaleffiActiveZones(coordinator))
    entities.append(CaleffiBoilerHoursToday(coordinator))
    entities.append(CaleffiBatteryReplacement(coordinator))
    async_add_entities(entities)

    # Battery sensor per zone device (valve head, sensor, ...).
    # Devices can appear after the first poll (device endpoint
    # failing once must not lose them forever), so add dynamically.
    known: set[str] = set()

    @callback
    def _add_battery_sensors() -> None:
        devices = (coordinator.data or {}).get("devices") or {}
        new = [
            CaleffiDeviceBattery(coordinator, key)
            for key in devices
            if key not in known
        ]
        known.update(key for key in devices if key not in known)
        if new:
            async_add_entities(new)

    _add_battery_sensors()
    entry.async_on_unload(coordinator.async_add_listener(_add_battery_sensors))


class CaleffiZoneTemperature(CaleffiZoneEntity, SensorEntity):
    """Room temperature measured by the zone thermostat."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_translation_key = "zone_temperature"

    def __init__(self, coordinator: CaleffiCoordinator, zone_key: str) -> None:
        super().__init__(coordinator, zone_key)
        self._attr_unique_id = f"{DOMAIN}_{zone_key}_temperature"
        zone = self.zone or {}
        self._attr_suggested_object_id = (
            f"caleffi_{slugify(str(zone.get('name', 'zona')))}_temperatura"
        )
        self._attr_name = f"Temperatura {zone.get('name', 'zona')}"

    @property
    def native_value(self) -> float | None:
        zone = self.zone
        return zone.get("temp_room") if zone else None


class CaleffiActiveZones(CoordinatorEntity[CaleffiCoordinator], SensorEntity):
    """Number of zones currently on (quick function not off)."""

    _attr_icon = "mdi:radiator"
    _attr_translation_key = "active_zones"
    _attr_suggested_object_id = "caleffi_zone_accese"

    def __init__(self, coordinator: CaleffiCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{DOMAIN}_active_zones"

    @property
    def native_value(self) -> int:
        if not self.coordinator.data:
            return 0
        return sum(
            1
            for zone in self.coordinator.data["zones"].values()
            if zone.get("quick_fun") not in ("off", "forced_off", None)
        )


class CaleffiBoilerHoursToday(
    CoordinatorEntity[CaleffiCoordinator], RestoreEntity, SensorEntity
):
    """Hours today with at least one zone on (boiler proxy).

    Accumulates between coordinator polls, resets at local midnight and
    restores after restart. state_class total with last_reset
    gives long-term statistics for seasonal analysis.
    """

    _attr_icon = "mdi:fire-clock"
    _attr_translation_key = "boiler_hours_today"
    _attr_suggested_object_id = "caleffi_ore_caldaia_oggi"
    _attr_native_unit_of_measurement = "h"
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_state_class = SensorStateClass.TOTAL
    _attr_suggested_display_precision = 2

    def __init__(self, coordinator: CaleffiCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{DOMAIN}_boiler_hours_today"
        self._seconds = 0.0
        self._last = None
        self._day = None
        self._attr_last_reset = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        now = dt_util.now()
        self._day = now.date()
        self._attr_last_reset = dt_util.start_of_local_day(now)
        if last is not None:
            try:
                self._seconds = float(last.state) * 3600
            except (TypeError, ValueError):
                self._seconds = 0.0
        self._last = now

    def _active(self) -> bool:
        if not self.coordinator.data:
            return False
        return any(
            zone.get("quick_fun") not in ("off", "forced_off", None)
            for zone in self.coordinator.data["zones"].values()
        )

    def _handle_coordinator_update(self) -> None:
        now = dt_util.now()
        if self._day is not None and now.date() != self._day:
            self._seconds = 0.0
            self._day = now.date()
            self._attr_last_reset = dt_util.start_of_local_day(now)
            self._last = now
        if self._last is not None and self._active():
            self._seconds += max(0.0, (now - self._last).total_seconds())
        self._last = now
        super()._handle_coordinator_update()

    @property
    def native_value(self) -> float:
        return round(self._seconds / 3600, 3)


class CaleffiDeviceBattery(CoordinatorEntity[CaleffiCoordinator], SensorEntity):
    """Battery level of one zone device (valve head or sensor).

    Created for every device the cloud lists, even when battery is
    null: the sensor then reads unknown instead of not existing,
    so a device that starts reporting later is already tracked.
    """

    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_translation_key = "device_battery"
    _attr_suggested_display_precision = 0

    def __init__(self, coordinator: CaleffiCoordinator, device_key: str) -> None:
        super().__init__(coordinator)
        self._device_key = device_key
        device = self.device or {}
        self._attr_unique_id = f"{DOMAIN}_{device_key}_battery"
        self._attr_suggested_object_id = battery_object_id(
            str(device.get("zone_name", "zona")), str(device.get("name", ""))
        )
        self._attr_name = battery_sensor_name(
            str(device.get("zone_name", "")), str(device.get("name", ""))
        )
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, str(device.get("code_sn", "")))},
            name=f"Caleffi CODE gateway {device.get('code_sn', '')}",
            manufacturer="Caleffi",
            model="CODE Gateway",
        )

    @property
    def device(self) -> dict | None:
        if not self.coordinator.data:
            return None
        return (self.coordinator.data.get("devices") or {}).get(
            self._device_key
        )

    @property
    def available(self) -> bool:
        return super().available and self.device is not None

    @property
    def native_value(self) -> float | None:
        device = self.device
        return device.get("battery") if device else None

    @property
    def extra_state_attributes(self) -> dict:
        device = self.device or {}
        trend = (
            ((self.coordinator.data or {}).get("trends") or {}).get("devices")
            or {}
        ).get(self._device_key) or {}
        return {
            "zona": device.get("zone_name"),
            "dispositivo": device.get("name"),
            "tipo": device.get("type_label"),
            "tipo_codice": device.get("type"),
            "seriale": device.get("serial"),
            "duid": device.get("duid"),
            "rssi_gateway": device.get("rssi_gateway"),
            "rssi_sensor": device.get("rssi_sensor"),
            "allarmi": decode_alarms(device.get("alarms"), device.get("type_label")),
            "allarmi_codice": f"0x{alarm_bitmask(device.get('alarms')):04X}",
            "firmware": device.get("firmware_version"),
            "hardware": device.get("hardware_version"),
            "trend_batteria": trend.get("battery"),
            "trend_rssi": trend.get("rssi"),
        }


class CaleffiBatteryReplacement(
    CoordinatorEntity[CaleffiCoordinator], SensorEntity
):
    """Devices whose battery forecast reaches the threshold soon.

    Count of devices at/below the battery threshold or forecast to
    reach it within the configured horizon. Devices with too little
    history have no forecast and are never counted on a guess.
    """

    _attr_icon = "mdi:battery-alert-variant-outline"
    _attr_translation_key = "battery_replacement"
    _attr_suggested_object_id = "caleffi_batterie_da_sostituire"
    _attr_name = "Batterie Caleffi da sostituire"
    _attr_native_unit_of_measurement = "dispositivi"

    def __init__(self, coordinator: CaleffiCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{DOMAIN}_battery_replacement"

    @property
    def _trends(self) -> dict:
        return (self.coordinator.data or {}).get("trends") or {}

    @property
    def native_value(self) -> int:
        return len(self._trends.get("da_sostituire") or [])

    @property
    def extra_state_attributes(self) -> dict:
        trends = self._trends
        return {
            "orizzonte_giorni": trends.get("orizzonte_giorni"),
            "dispositivi": [
                (
                    f"{e['dispositivo']}: {e['batteria']:.0f}%"
                    + (
                        f", ~{e['giorni_stimati']:.0f} giorni"
                        if e.get("giorni_stimati")
                        else ", già sotto soglia"
                    )
                )
                for e in trends.get("da_sostituire") or []
                if e.get("batteria") is not None
            ],
            "rssi_in_degrado": [
                f"{e['dispositivo']}: RSSI {e['rssi']:.0f}"
                for e in trends.get("rssi_in_degrado") or []
                if e.get("rssi") is not None
            ],
        }
