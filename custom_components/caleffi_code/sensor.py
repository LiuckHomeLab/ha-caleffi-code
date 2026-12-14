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
from homeassistant.helpers.update_coordinator import CoordinatorEntity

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
