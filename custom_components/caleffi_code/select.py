"""Select platform: gateway-wide quick function (all zones)."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, QUICK_FUN_BY_NAME, QUICK_FUN_BY_VALUE
from .coordinator import CaleffiCoordinator

# Gateway presets shown in the app: Auto, Eco, Holiday, Boost, Off.
GATEWAY_PRESETS = ["auto", "eco", "holiday", "party", "off"]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: CaleffiCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        CaleffiGatewayPreset(coordinator, gateway["code_sn"])
        for gateway in coordinator.data["gateways"]
    )


class CaleffiGatewayPreset(CoordinatorEntity[CaleffiCoordinator], SelectEntity):
    """Quick function applied to every zone of one gateway."""

    _attr_icon = "mdi:radiator"
    _attr_options = GATEWAY_PRESETS
    _attr_translation_key = "gateway_preset"
    _attr_has_entity_name = True

    def __init__(self, coordinator: CaleffiCoordinator, code_sn: str) -> None:
        super().__init__(coordinator)
        self._code_sn = code_sn
        self._attr_unique_id = f"{DOMAIN}_{code_sn}_gateway_preset"
        self._attr_suggested_object_id = f"caleffi_gateway_{code_sn.lower()}_funzione"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, code_sn)},
            name=f"Caleffi CODE gateway {code_sn}",
            manufacturer="Caleffi",
            model="CODE Gateway",
        )

    def _gateway(self) -> dict | None:
        if not self.coordinator.data:
            return None
        for gateway in self.coordinator.data["gateways"]:
            if gateway["code_sn"] == self._code_sn:
                return gateway
        return None

    @property
    def current_option(self) -> str | None:
        gateway = self._gateway()
        if not gateway:
            return None
        value = gateway.get("quick_fun_value")
        if value is None and self.coordinator.data:
            # Fall back: if every zone shares a quick function, show it.
            values = {
                zone.get("quick_fun")
                for zone in self.coordinator.data["zones"].values()
                if zone.get("code_sn") == self._code_sn
            }
            # off e forced_off sono entrambi "spento": gateway su Off.
            if values and values <= {"off", "forced_off"}:
                return "off"
            return values.pop() if len(values) == 1 else None
        return QUICK_FUN_BY_VALUE.get(value)

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.client.async_set_gateway_quick(
            self._code_sn, QUICK_FUN_BY_NAME[option]
        )
        await self.coordinator.async_request_refresh()
