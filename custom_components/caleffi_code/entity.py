"""Base entity for Caleffi CODE zones."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, NAME
from .coordinator import CaleffiCoordinator


def slugify(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "_", ascii_text).strip("_") or "zona"


class CaleffiZoneEntity(CoordinatorEntity[CaleffiCoordinator]):
    """Entity bound to one zone of one gateway."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: CaleffiCoordinator, zone_key: str) -> None:
        super().__init__(coordinator)
        self._zone_key = zone_key
        zone = self.zone or {}
        self._attr_unique_id = f"{DOMAIN}_{zone_key}"
        self._attr_suggested_object_id = f"caleffi_{slugify(str(zone.get('name', 'zona')))}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, str(zone.get("code_sn", "")))},
            name=f"Caleffi CODE gateway {zone.get('code_sn', '')}",
            manufacturer="Caleffi",
            model="CODE Gateway",
        )

    @property
    def zone(self) -> dict[str, Any] | None:
        if not self.coordinator.data:
            return None
        return self.coordinator.data["zones"].get(self._zone_key)

    @property
    def available(self) -> bool:
        return super().available and self.zone is not None
