"""Climate platform for Caleffi CODE zones."""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, OFF_PRESETS, PRESET_MODES, QUICK_FUN_BY_NAME
from .coordinator import CaleffiCoordinator
from .entity import CaleffiZoneEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: CaleffiCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        CaleffiClimate(coordinator, key)
        for key in coordinator.data["zones"]
    )


class CaleffiClimate(CaleffiZoneEntity, ClimateEntity):
    """One radiator zone."""

    _attr_translation_key = "zone"
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_target_temperature_step = 0.5
    _attr_min_temp = 5.0
    _attr_max_temp = 30.0
    _attr_hvac_modes = [HVACMode.HEAT, HVACMode.OFF]
    _attr_preset_modes = PRESET_MODES
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.PRESET_MODE
        | ClimateEntityFeature.TURN_OFF
        | ClimateEntityFeature.TURN_ON
    )

    @property
    def name(self) -> str | None:
        zone = self.zone
        return str(zone["name"]) if zone else None

    @property
    def native_current_temperature(self) -> float | None:
        zone = self.zone
        return zone["temp_room"] if zone else None

    @property
    def native_target_temperature(self) -> float | None:
        zone = self.zone
        return zone["temp_set"] if zone else None

    @property
    def preset_mode(self) -> str | None:
        zone = self.zone
        if not zone:
            return None
        preset = zone.get("quick_fun")
        return preset if preset in PRESET_MODES else None

    @property
    def hvac_mode(self) -> HVACMode:
        zone = self.zone
        if zone and zone.get("quick_fun") in OFF_PRESETS:
            return HVACMode.OFF
        return HVACMode.HEAT

    @property
    def hvac_action(self) -> HVACAction:
        if self.hvac_mode == HVACMode.OFF:
            return HVACAction.OFF
        current, target = self.native_current_temperature, self.native_target_temperature
        if current is not None and target is not None and current < target - 0.2:
            return HVACAction.HEATING
        return HVACAction.IDLE

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        zone = self.zone or {}
        return {
            "gateway": zone.get("code_sn"),
            "zone_id": zone.get("zone_id"),
            "quick_function": zone.get("quick_fun"),
            "quick_function_value": zone.get("quick_fun_value"),
            "devices": zone.get("dev_count"),
            "summer": zone.get("summer"),
        }

    async def async_set_temperature(self, **kwargs: Any) -> None:
        temperature = kwargs.get(ATTR_TEMPERATURE)
        zone = self.zone
        if temperature is None or not zone:
            return
        await self.coordinator.client.async_set_zone(
            zone["code_sn"],
            zone["zone_id"],
            temp_set_c=float(temperature),
            quick_fun_value=QUICK_FUN_BY_NAME["manual"],
        )
        await self.coordinator.async_request_refresh()

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        zone = self.zone
        if not zone or preset_mode not in QUICK_FUN_BY_NAME:
            return
        await self.coordinator.client.async_set_zone(
            zone["code_sn"],
            zone["zone_id"],
            quick_fun_value=QUICK_FUN_BY_NAME[preset_mode],
        )
        await self.coordinator.async_request_refresh()

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        zone = self.zone
        if not zone:
            return
        preset = "off" if hvac_mode == HVACMode.OFF else "auto"
        await self.coordinator.client.async_set_zone(
            zone["code_sn"],
            zone["zone_id"],
            quick_fun_value=QUICK_FUN_BY_NAME[preset],
        )
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self) -> None:
        await self.async_set_hvac_mode(HVACMode.OFF)

    async def async_turn_on(self) -> None:
        await self.async_set_hvac_mode(HVACMode.HEAT)
