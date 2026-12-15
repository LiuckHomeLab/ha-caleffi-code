"""Pure state helpers: partial-poll merge and heating debounce."""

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
