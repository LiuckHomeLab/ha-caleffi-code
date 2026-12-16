"""Pure state helpers: partial-poll merge, heating debounce, devices."""

from __future__ import annotations

from typing import Any

OFF_QUICK = ("off", "forced_off", None)


def active_zone_names(zones: dict[str, dict[str, Any]]) -> list[str]:
    return [
        str(zone.get("name"))
        for zone in zones.values()
        if zone.get("quick_fun") not in OFF_QUICK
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
        if not device.get("alarms_known", True):
            device["alarms"] = old.get("alarms", [])
            device["alarms_known"] = old.get("alarms_known", True)
        merged[key] = device
    for key, device in previous.items():
        if key not in merged:
            merged[key] = device
    return merged
