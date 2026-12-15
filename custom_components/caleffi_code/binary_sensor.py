"""Binary sensor platform: zone alarms."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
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
        CaleffiZoneProblem(coordinator, key)
        for key in coordinator.data["zones"]
    ]
    entities.append(CaleffiHeatingActive(coordinator))
    async_add_entities(entities)


class CaleffiZoneProblem(CaleffiZoneEntity, BinarySensorEntity):
    """On when the zone reports alarms/warnings."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_translation_key = "zone_problem"

    def __init__(self, coordinator: CaleffiCoordinator, zone_key: str) -> None:
        super().__init__(coordinator, zone_key)
        self._attr_unique_id = f"{DOMAIN}_{zone_key}_problem"
        zone = self.zone or {}
        self._attr_suggested_object_id = (
            f"caleffi_{slugify(str(zone.get('name', 'zona')))}_allarme"
        )
        self._attr_name = f"Allarme {zone.get('name', 'zona')}"

    @property
    def is_on(self) -> bool:
        zone = self.zone
        return bool(zone and zone.get("alarms"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        zone = self.zone or {}
        return {"alarms": zone.get("alarms", []), "zona": zone.get("name")}


class CaleffiHeatingActive(CoordinatorEntity[CaleffiCoordinator], BinarySensorEntity):
    """On when at least one zone is calling for heat (boiler proxy).

    A zone counts as on when its quick function is not off/forced_off.
    History of this entity is the general boiler on/off timeline.
    """

    _attr_device_class = BinarySensorDeviceClass.HEAT
    _attr_translation_key = "heating_active"
    _attr_suggested_object_id = "caleffi_riscaldamento_attivo"

    def __init__(self, coordinator: CaleffiCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{DOMAIN}_heating_active"

    def _active_zones(self) -> list[str]:
        if not self.coordinator.data:
            return []
        return [
            str(zone.get("name"))
            for zone in self.coordinator.data["zones"].values()
            if zone.get("quick_fun") not in ("off", "forced_off", None)
        ]

    @property
    def is_on(self) -> bool:
        return bool(self._active_zones())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        active = self._active_zones()
        return {"zone_accese": active, "conteggio": len(active)}
