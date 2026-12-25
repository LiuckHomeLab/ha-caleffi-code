"""Pure state helpers: partial-poll merge, heating debounce, devices."""

from __future__ import annotations

from typing import Any

OFF_QUICK = ("off", "forced_off", None)


def zone_is_heating(zone: dict[str, Any]) -> bool:
    """True only when the zone is really calling for heat.

    Auto/heat mode alone is not demand: with the room already above
    target the valve is closed and the radiator is off. The cloud API
    exposes no valve position, so demand is the same hysteresis used
    for ``hvac_action`` (current below target - 0.2 °C).
    """
    if zone.get("quick_fun") in OFF_QUICK or zone.get("summer"):
        return False
    try:
        current = float(zone["temp_room"])
        target = float(zone["temp_set"])
    except (KeyError, TypeError, ValueError):
        return False
    return current < target - 0.2


def active_zone_names(zones: dict[str, dict[str, Any]]) -> list[str]:
    """Names of zones really calling for heat, not merely enabled."""
    return [
        str(zone.get("name"))
        for zone in zones.values()
        if zone_is_heating(zone)
    ]


def merge_zones(
    previous: dict[str, dict[str, Any]] | None,
    fresh: dict[str, dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], bool]:
    """Merge a fresh poll over the last known zones.

    Returns (zones, complete). A poll is incomplete when it has no
    zones, drops a previously known zone, or a zone lacks its quick
    function / alarms fields; incomplete fields keep last known
    values instead of flipping entities off / clearing alarms.
    """
    previous = previous or {}
    if not fresh:
        return dict(previous), False
    complete = set(previous) <= set(fresh)
    merged: dict[str, dict[str, Any]] = {}
    for key, zone in fresh.items():
        old = previous.get(key)
        if old is None:
            merged[key] = zone
            if zone.get("quick_fun") is None:
                complete = False
            continue
        zone = dict(zone)
        if zone.get("quick_fun") is None:
            complete = False
            zone["quick_fun"] = old.get("quick_fun")
            zone["quick_fun_value"] = old.get("quick_fun_value")
        if not zone.get("alarms_known", True):
            complete = False
            zone["alarms"] = old.get("alarms", [])
            zone["alarms_known"] = old.get("alarms_known", True)
        merged[key] = zone
    for key, zone in previous.items():
        if key not in merged:
            merged[key] = zone
    return merged, complete


class HeatingDebouncer:
    """Confirm heating on/off only after it holds for `hold_seconds`.

    Brief cloud transients (a zone reporting auto for ~10 s) never
    reach the entity; a real change is accepted once the candidate
    state has been continuously observed for the hold time. The
    first observation after startup is accepted immediately.
    """

    def __init__(self, hold_seconds: float = 60.0) -> None:
        self.hold_seconds = hold_seconds
        self.confirmed: bool | None = None
        self._candidate: bool | None = None
        self._candidate_since: float | None = None

    def observe(self, value: bool, now: float) -> bool:
        if self.confirmed is None:
            self.confirmed = value
            return value
        if value == self.confirmed:
            self._candidate = None
            self._candidate_since = None
            return self.confirmed
        if self._candidate != value:
            self._candidate = value
            self._candidate_since = now
            return self.confirmed
        if now - (self._candidate_since or now) >= self.hold_seconds:
            self.confirmed = value
            self._candidate = None
            self._candidate_since = None
        return self.confirmed

    @property
    def pending(self) -> bool:
        return self._candidate is not None


import re
import unicodedata


def slugify(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", str(text))
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "_", ascii_text).strip("_") or "dispositivo"


def battery_sensor_name(zone_name: str, device_name: str) -> str:
    """'Batteria <zona> <dispositivo>', without repeating the zone."""
    zone = str(zone_name or "").strip()
    device = str(device_name or "").strip() or "dispositivo"
    if zone and slugify(zone) in slugify(device):
        return f"Batteria {device}"
    return f"Batteria {zone} {device}".replace("  ", " ").strip()


def battery_object_id(zone_name: str, device_name: str) -> str:
    zone_slug = slugify(zone_name or "zona")
    device_slug = slugify(device_name or "dispositivo")
    if device_slug == zone_slug or device_slug.startswith(zone_slug + "_"):
        return f"caleffi_{device_slug}_batteria"
    return f"caleffi_{zone_slug}_{device_slug}_batteria"


def merge_devices(
    previous: dict[str, dict[str, Any]] | None,
    fresh: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Merge device telemetry over last known, holding partial data.

    A device missing from a poll, a null battery, or missing alarms
    keep the last known values instead of flipping to unknown /
    clearing alarms (same principle as merge_zones).
    """
    previous = previous or {}
    if not fresh:
        return dict(previous)
    merged: dict[str, dict[str, Any]] = {}
    for key, device in fresh.items():
        old = previous.get(key)
        if old is None:
            merged[key] = device
            continue
        device = dict(device)
        if device.get("battery") is None and old.get("battery") is not None:
            device["battery"] = old["battery"]
        for field in ("rssi_gateway", "rssi_sensor"):
            if device.get(field) is None and old.get(field) is not None:
                device[field] = old[field]
        if not device.get("alarms_known", True):
            device["alarms"] = old.get("alarms", [])
            device["alarms_known"] = old.get("alarms_known", True)
        merged[key] = device
    for key, device in previous.items():
        if key not in merged:
            merged[key] = device
    return merged


def _number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def device_rssi(device: dict[str, Any]) -> float | None:
    """Weakest known RSSI on the Caleffi positive scale.

    Live values are positive (roughly 58 weak to 110 strong). Null,
    invalid and negative values are ignored instead of inventing a
    scale conversion that could produce false alerts.
    """
    values = [
        value
        for value in (
            _number(device.get("rssi_gateway")),
            _number(device.get("rssi_sensor")),
        )
        if value is not None and value >= 0
    ]
    return min(values) if values else None


def _alert_entry(key: str, device: dict[str, Any], value: float) -> dict[str, Any]:
    zone = str(device.get("zone_name") or "").strip()
    name = str(device.get("name") or "dispositivo").strip()
    label = name if not zone or slugify(zone) in slugify(name) else f"{zone} {name}"
    return {
        "key": key,
        "dispositivo": label,
        "zona": zone or None,
        "tipo": device.get("type_label"),
        "valore": value,
    }


class DeviceAlertTracker:
    """Aggregated low-battery / weak-RSSI alerts with hysteresis.

    The first observation is a baseline: devices already in alert are
    reported in the current lists but not as "new", so a restart does
    not re-notify known problems. Afterwards only devices entering
    alert are new; clearing requires threshold + hysteresis.
    """

    def __init__(self, hysteresis: float = 5) -> None:
        self.hysteresis = float(hysteresis)
        self._battery_keys: set[str] | None = None
        self._rssi_keys: set[str] | None = None

    def observe(
        self,
        devices: dict[str, dict[str, Any]],
        battery_threshold: float,
        rssi_threshold: float,
    ) -> dict[str, Any]:
        battery_now: dict[str, dict[str, Any]] = {}
        rssi_now: dict[str, dict[str, Any]] = {}
        for key, device in (devices or {}).items():
            battery = _number(device.get("battery"))
            was_battery = self._battery_keys is not None and key in self._battery_keys
            battery_limit = battery_threshold + (self.hysteresis if was_battery else 0)
            if battery is not None and battery <= battery_limit:
                battery_now[key] = _alert_entry(key, device, battery)
            rssi = device_rssi(device)
            was_rssi = self._rssi_keys is not None and key in self._rssi_keys
            rssi_limit = rssi_threshold + (self.hysteresis if was_rssi else 0)
            if rssi is not None and rssi <= rssi_limit:
                rssi_now[key] = _alert_entry(key, device, rssi)
        baseline = self._battery_keys is None
        new_battery = [] if baseline else [
            entry for key, entry in battery_now.items()
            if key not in (self._battery_keys or set())
        ]
        new_rssi = [] if baseline else [
            entry for key, entry in rssi_now.items()
            if key not in (self._rssi_keys or set())
        ]
        self._battery_keys = set(battery_now)
        self._rssi_keys = set(rssi_now)
        sort = lambda entries: sorted(entries, key=lambda e: (e["valore"], e["dispositivo"]))
        return {
            "battery": sort(list(battery_now.values())),
            "rssi": sort(list(rssi_now.values())),
            "new_battery": sort(new_battery),
            "new_rssi": sort(new_rssi),
            "baseline": baseline,
            "battery_threshold": battery_threshold,
            "rssi_threshold": rssi_threshold,
        }
