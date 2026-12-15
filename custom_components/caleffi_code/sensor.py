"""Sensor platform: zone room temperature."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import CaleffiCoordinator
from .entity import CaleffiZoneEntity, slugify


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
    async_add_entities(entities)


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
