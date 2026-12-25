"""Binary sensor platform: zone alarms."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import decode_alarms
from .const import DOMAIN
from .coordinator import CaleffiCoordinator
from .entity import CaleffiZoneEntity, slugify
from .state import HeatingDebouncer, active_zone_names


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
    entities.extend(
        CaleffiWindowOpen(coordinator, key)
        for key in coordinator.data["zones"]
    )
    entities.append(CaleffiHeatingActive(coordinator))
    entities.append(CaleffiLowBattery(coordinator))
    entities.append(CaleffiWeakSignal(coordinator))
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
        self._last_alarms = (zone.get("alarms") or []) if zone else []

    @property
    def is_on(self) -> bool:
        zone = self.zone
        if zone is None or not zone.get("alarms_known", True):
            return bool(getattr(self, "_last_alarms", []))
        self._last_alarms = zone.get("alarms") or []
        return bool(self._last_alarms)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        zone = self.zone or {}
        alarms = zone.get("alarms")
        if alarms is None or not zone.get("alarms_known", True):
            alarms = getattr(self, "_last_alarms", [])
        descriptions = []
        devices = (self.coordinator.data or {}).get("devices") or {}
        for device in devices.values():
            if (
                device.get("code_sn") == zone.get("code_sn")
                and str(device.get("zone_id")) == str(zone.get("zone_id"))
            ):
                for text in decode_alarms(
                    device.get("alarms"), device.get("type_label")
                ):
                    descriptions.append(f"{device.get('name')}: {text}")
        return {
            "alarms": alarms,
            "allarmi_descrizione": descriptions,
            "zona": zone.get("name"),
        }


class CaleffiHeatingActive(CoordinatorEntity[CaleffiCoordinator], BinarySensorEntity):
    """On when at least one zone is calling for heat (boiler proxy).

    A zone counts only when really calling for heat (enabled and room
    below target - 0.2 °C); Auto above target is idle, valve closed.
    History of this entity is the general boiler on/off timeline.
    """

    _attr_device_class = BinarySensorDeviceClass.HEAT
    _attr_translation_key = "heating_active"
    _attr_suggested_object_id = "caleffi_riscaldamento_attivo"
    _attr_name = "Riscaldamento attivo"

    def __init__(self, coordinator: CaleffiCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{DOMAIN}_heating_active"
        self._debouncer = HeatingDebouncer(hold_seconds=60)
        self._cancel_timer = None
        self._last_active: list[str] = []

    def _active_zones(self) -> list[str]:
        if not self.coordinator.data:
            return list(self._last_active)
        return active_zone_names(self.coordinator.data["zones"])

    def _handle_coordinator_update(self) -> None:
        import time

        active = self._active_zones()
        confirmed = self._debouncer.observe(bool(active), time.monotonic())
        if confirmed:
            self._last_active = active
        if self._debouncer.pending and self._cancel_timer is None:
            @callback
            def _confirm(_now) -> None:
                self._cancel_timer = None
                self._handle_coordinator_update()

            self._cancel_timer = async_call_later(
                self.hass, 61, _confirm
            )
        super()._handle_coordinator_update()

    async def async_will_remove_from_hass(self) -> None:
        if self._cancel_timer is not None:
            self._cancel_timer()
            self._cancel_timer = None
        await super().async_will_remove_from_hass()

    @property
    def is_on(self) -> bool:
        if self._debouncer.confirmed is None:
            import time

            return self._debouncer.observe(
                bool(self._active_zones()), time.monotonic()
            )
        return self._debouncer.confirmed

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        active = self._active_zones() if self.is_on else []
        return {"zone_accese": active, "conteggio": len(active)}


class _CaleffiDeviceAlert(CoordinatorEntity[CaleffiCoordinator], BinarySensorEntity):
    """Aggregated device alert (low battery or weak RSSI)."""

    _alert_key = ""
    _unit = ""

    @property
    def _alerts(self) -> dict[str, Any]:
        return ((self.coordinator.data or {}).get("alerts") or {})

    @property
    def _entries(self) -> list[dict[str, Any]]:
        return list(self._alerts.get(self._alert_key) or [])

    @property
    def is_on(self) -> bool:
        return bool(self._entries)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        entries = self._entries
        threshold = self._alerts.get(f"{self._alert_key}_threshold")
        return {
            "conteggio": len(entries),
            "soglia": threshold,
            "minimo": min((e["valore"] for e in entries), default=None),
            "dispositivi": [
                f"{e['dispositivo']}: {e['valore']:.0f}{self._unit}"
                for e in entries
            ],
        }


class CaleffiLowBattery(_CaleffiDeviceAlert):
    """On when at least one device battery is at/below threshold."""

    _attr_device_class = BinarySensorDeviceClass.BATTERY
    _attr_translation_key = "low_battery"
    _attr_suggested_object_id = "caleffi_batterie_scariche"
    _attr_name = "Batterie Caleffi scariche"
    _alert_key = "battery"
    _unit = "%"

    def __init__(self, coordinator: CaleffiCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{DOMAIN}_low_battery"


class CaleffiWeakSignal(_CaleffiDeviceAlert):
    """On when at least one device RSSI is at/below threshold."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_translation_key = "weak_signal"
    _attr_suggested_object_id = "caleffi_segnale_debole"
    _attr_name = "Segnale Caleffi debole"
    _attr_icon = "mdi:wifi-alert"
    _alert_key = "rssi"
    _unit = ""

    def __init__(self, coordinator: CaleffiCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{DOMAIN}_weak_signal"


class CaleffiWindowOpen(CaleffiZoneEntity, BinarySensorEntity):
    """On when a fast temperature drop suggests an open window."""

    _attr_device_class = BinarySensorDeviceClass.WINDOW
    _attr_translation_key = "window_open"

    def __init__(self, coordinator: CaleffiCoordinator, zone_key: str) -> None:
        super().__init__(coordinator, zone_key)
        self._attr_unique_id = f"{DOMAIN}_{zone_key}_window_open"
        zone = self.zone or {}
        self._attr_suggested_object_id = (
            f"caleffi_{slugify(str(zone.get('name', 'zona')))}_finestra_aperta"
        )
        self._attr_name = f"Finestra aperta {zone.get('name', 'zona')}"

    @property
    def _window(self) -> dict[str, Any]:
        return ((self.coordinator.data or {}).get("window") or {}).get(
            self._zone_key, {}
        )

    @property
    def is_on(self) -> bool:
        return bool(self._window.get("aperta"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        window = self._window
        return {
            "zona": (self.zone or {}).get("name"),
            "abilitata": window.get("abilitata"),
            "calo_rilevato": window.get("calo"),
            "temperatura_prima": window.get("temperatura_prima"),
        }
