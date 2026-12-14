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

from .const import DOMAIN
from .coordinator import CaleffiCoordinator
from .entity import CaleffiZoneEntity, slugify


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: CaleffiCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        CaleffiZoneProblem(coordinator, key)
        for key in coordinator.data["zones"]
    )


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

    @property
    def is_on(self) -> bool:
        zone = self.zone
        return bool(zone and zone.get("alarms"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        zone = self.zone or {}
        return {"alarms": zone.get("alarms", [])}
