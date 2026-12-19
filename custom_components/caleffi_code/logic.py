"""Pure logic for trends, window detection, pre-heat/away, zone copy.

No Home Assistant imports: everything here is unit-testable with
fixtures. The coordinator owns persistence, entity reads and writes;
this module only decides.
"""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Any

DAY = 86400.0
OFF_PRESETS = {"off", "forced_off"}
# Presets a zone may be restored / pre-heated from: the low-energy
# ones. Off/forced-off/manual are deliberate user choices and are
# never overridden by automation (frost protection excepted).
LOW_PRESETS = {"eco", "holiday"}
AWAY_SOURCE_PRESETS = {"auto", "manual", "party"}
SCHEDULE_KEYS = (
    "schedule",
    "schedules",
    "programming",
    "program",
    "timetable",
    "weekly_program",
    "weekly_schedule",
    "cronoprogramma",
    "programmazione",
)


def _slug(text: Any) -> str:
    normalized = unicodedata.normalize("NFKD", str(text))
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "_", ascii_text).strip("_")


# ---------------------------------------------------------------- trends

def record_sample(
    samples: list[list[float]],
    ts: float,
    value: float | None,
    *,
    min_interval_sec: float = 6 * 3600,
    retention_days: float = 180,
    max_samples: int = 500,
) -> bool:
    """Append a sample if changed or old enough; prune. True if changed."""
    if value is None or not math.isfinite(value):
        return False
    changed = False
    if samples:
        last_ts, last_value = samples[-1]
        if ts <= last_ts:
            return False
        if value == last_value and ts - last_ts < min_interval_sec:
            return False
    samples.append([float(ts), float(value)])
    changed = True
    cutoff = ts - retention_days * DAY
    while samples and samples[0][0] < cutoff:
        samples.pop(0)
        changed = True
    while len(samples) > max_samples:
        samples.pop(0)
        changed = True
    return changed


def _segment_after_reset(
    samples: list[list[float]], reset_jump: float | None
) -> list[list[float]]:
    """Drop history before a big upward jump (battery replaced)."""
    if not reset_jump:
        return samples
    start = 0
    for i in range(1, len(samples)):
        if samples[i][1] - samples[i - 1][1] >= reset_jump:
            start = i
    return samples[start:]


def analyze_trend(
    samples: list[list[float]],
    *,
    threshold: float,
    min_samples: int = 5,
    min_span_days: float = 7,
    horizon_days: float = 30,
    min_slope_per_day: float = 0.05,
    reset_jump: float | None = None,
) -> dict[str, Any]:
    """Linear trend + days-to-threshold forecast, honestly gated.

    No forecast is produced with too few samples, too short a span,
    a flat/rising slope, or a fit too poor to trust (R2 < 0.2):
    ``giorni_stimati`` stays None and ``stato`` says why.
    """
    data = _segment_after_reset(
        sorted([list(s) for s in samples if s and len(s) == 2]), reset_jump
    )
    result: dict[str, Any] = {
        "stato": "dati_insufficienti",
        "campioni": len(data),
        "giorni_osservati": 0.0,
        "valore_attuale": data[-1][1] if data else None,
        "pendenza_al_giorno": None,
        "giorni_stimati": None,
        "soglia": threshold,
        "entro_orizzonte": False,
        "affidabilita_r2": None,
    }
    if not data:
        return result
    span_days = (data[-1][0] - data[0][0]) / DAY
    result["giorni_osservati"] = round(span_days, 2)
    current = data[-1][1]
    if current <= threshold:
        result["stato"] = "sotto_soglia"
        result["giorni_stimati"] = 0.0
        result["entro_orizzonte"] = True
    if len(data) < max(2, min_samples) or span_days < min_span_days:
        return result
    # Least-squares slope (value per day).
    xs = [(s[0] - data[0][0]) / DAY for s in data]
    ys = [s[1] for s in data]
    n = len(xs)
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    sxx = sum((x - mean_x) ** 2 for x in xs)
    if sxx <= 0:
        return result
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / sxx
    intercept = mean_y - slope * mean_x
    ss_tot = sum((y - mean_y) ** 2 for y in ys)
    ss_res = sum((y - (intercept + slope * x)) ** 2 for x, y in zip(xs, ys))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
    result["pendenza_al_giorno"] = round(slope, 4)
    result["affidabilita_r2"] = round(r2, 3)
    if result["stato"] == "sotto_soglia":
        return result
    if slope >= -abs(min_slope_per_day):
        result["stato"] = "stabile"
        return result
    if r2 < 0.2:
        result["stato"] = "incerto"
        return result
    days = (current - threshold) / (-slope)
    result["stato"] = "in_calo"
    result["giorni_stimati"] = round(days, 1)
    result["entro_orizzonte"] = days <= horizon_days
    return result


# ------------------------------------------------------- window detection

class WindowOpenDetector:
    """Detect an open window from a fast room-temperature drop.

    Anti-false-positive rules: the drop must reach ``drop_c`` within
    ``window_minutes``, be backed by at least ``min_samples`` samples
    and already be mostly present in the previous sample (a single
    spiky reading never triggers), and by default the zone must be
    heating (a setback with heating off is not a window). The state
    clears on recovery toward the pre-drop baseline, on a clear rise
    from the minimum, or after ``max_open_minutes``.
    """

    def __init__(
        self,
        *,
        drop_c: float = 1.5,
        window_minutes: float = 15,
        require_heating: bool = True,
        min_samples: int = 3,
        recovery_margin_c: float = 0.5,
        recovery_rise_c: float = 0.8,
        max_open_minutes: float = 120,
    ) -> None:
        self.drop_c = float(drop_c)
        self.window_sec = float(window_minutes) * 60
        self.require_heating = require_heating
        self.min_samples = int(min_samples)
        self.recovery_margin_c = float(recovery_margin_c)
        self.recovery_rise_c = float(recovery_rise_c)
        self.max_open_sec = float(max_open_minutes) * 60
        self.is_open = False
        self.opened_at: float | None = None
        self.baseline: float | None = None
        self.min_temp: float | None = None
        self.last_drop: float | None = None
        self._samples: list[tuple[float, float]] = []

    def observe(
        self, ts: float, temp: float | None, heating_on: bool
    ) -> bool:
        """Feed one sample; returns True only on the opening edge."""
        if temp is None or not math.isfinite(temp):
            return False
        self._samples.append((float(ts), float(temp)))
        cutoff = ts - max(self.window_sec, self.max_open_sec)
        self._samples = [s for s in self._samples if s[0] >= cutoff]

        if self.is_open:
            self.min_temp = min(self.min_temp or temp, temp)
            recovered = (
                self.baseline is not None
                and temp >= self.baseline - self.recovery_margin_c
            ) or (
                self.min_temp is not None
                and temp >= self.min_temp + self.recovery_rise_c
            )
            timed_out = (
                self.opened_at is not None
                and ts - self.opened_at >= self.max_open_sec
            )
            if recovered or timed_out:
                self.is_open = False
                self.opened_at = None
                self.baseline = None
                self.min_temp = None
                self._samples = [(float(ts), float(temp))]
            return False

        if self.require_heating and not heating_on:
            # Keep only the latest sample as a future baseline seed.
            self._samples = [(float(ts), float(temp))]
            return False
        window = [s for s in self._samples if s[0] >= ts - self.window_sec]
        if len(window) < self.min_samples:
            return False
        peak_ts, peak = max(window, key=lambda s: s[1])
        drop = peak - temp
        self.last_drop = round(drop, 2)
        if drop < self.drop_c or peak_ts >= ts:
            return False
        # Confirmation: previous sample already showed most of the drop.
        previous = window[-2][1]
        if peak - previous < self.drop_c * 0.7:
            return False
        self.is_open = True
        self.opened_at = float(ts)
        self.baseline = peak
        self.min_temp = temp
        return True


# ---------------------------------------------------- pre-heat / away

def preheat_lead_minutes(
    outdoor_temp: float | None,
    *,
    base_lead_min: float,
    lead_per_degree_min: float,
    ref_outdoor_c: float,
    max_lead_min: float,
) -> float:
    """Weather-compensated lead time, capped. Unknown weather = base."""
    lead = float(base_lead_min)
    if outdoor_temp is not None and math.isfinite(outdoor_temp):
        lead += max(0.0, ref_outdoor_c - outdoor_temp) * lead_per_degree_min
    return min(float(max_lead_min), max(0.0, lead))


def plan_climate_actions(
    *,
    enabled: bool,
    now: float,
    zones: dict[str, dict[str, Any]],
    presence: str | None,
    away_since: float | None,
    previous_presets: dict[str, dict[str, Any]],
    return_ts: float | None,
    outdoor_temp: float | None,
    preheat_done_for: float | None,
    frost_active: set[str],
    away_delay_min: float = 30,
    away_preset: str = "eco",
    base_lead_min: float = 45,
    lead_per_degree_min: float = 5,
    ref_outdoor_c: float = 5,
    max_lead_min: float = 180,
    comfort_temp_c: float = 0,
    max_temp_c: float = 23,
    frost_temp_c: float = 5,
) -> list[dict[str, Any]]:
    """Decide zone writes for away / pre-heat / frost. Pure.

    Priority: frost protection, restore-on-home, pre-heat, away.
    Zones in off/forced_off/manual are never overridden except by
    frost protection; zones the user changed after an away action
    (no longer in the away preset) are left alone on restore.
    """
    if not enabled:
        return []
    actions: list[dict[str, Any]] = []

    # 1) Frost protection, independent of presence.
    for key, zone in zones.items():
        temp = zone.get("temp_room")
        if (
            temp is not None
            and temp <= frost_temp_c
            and zone.get("quick_fun") in OFF_PRESETS | LOW_PRESETS
            and key not in frost_active
        ):
            actions.append(
                {
                    "zone_key": key,
                    "preset": "manual",
                    "temp_set": min(max_temp_c, frost_temp_c + 1),
                    "reason": "antigelo",
                }
            )
    if actions:
        return actions

    # 2) Back home: restore exactly what away mode changed.
    if presence == "home" and previous_presets:
        for key, saved in previous_presets.items():
            zone = zones.get(key)
            if zone and zone.get("quick_fun") == away_preset:
                actions.append(
                    {
                        "zone_key": key,
                        "preset": saved.get("preset") or "auto",
                        "temp_set": saved.get("temp_set"),
                        "reason": "rientro",
                    }
                )
        return actions

    # 3) Pre-heat before a planned return.
    if (
        return_ts is not None
        and presence != "home"
        and preheat_done_for != return_ts
    ):
        lead = preheat_lead_minutes(
            outdoor_temp,
            base_lead_min=base_lead_min,
            lead_per_degree_min=lead_per_degree_min,
            ref_outdoor_c=ref_outdoor_c,
            max_lead_min=max_lead_min,
        )
        if return_ts - lead * 60 <= now <= return_ts + 30 * 60:
            for key, zone in zones.items():
                if (
                    zone.get("quick_fun") not in LOW_PRESETS
                    and key not in previous_presets
                ):
                    # Deliberately off/manual zones stay untouched,
                    # even when the away preset itself is "off".
                    continue
                if comfort_temp_c and comfort_temp_c > 0:
                    temp = zone.get("temp_room")
                    if temp is not None and temp >= comfort_temp_c:
                        continue
                    actions.append(
                        {
                            "zone_key": key,
                            "preset": "manual",
                            "temp_set": min(max_temp_c, comfort_temp_c),
                            "reason": "pre_riscaldamento",
                        }
                    )
                else:
                    actions.append(
                        {
                            "zone_key": key,
                            "preset": "auto",
                            "temp_set": None,
                            "reason": "pre_riscaldamento",
                        }
                    )
            if actions:
                return actions

    # 4) Away: only after the configured delay, only heating presets.
    if (
        presence == "away"
        and away_since is not None
        and now - away_since >= away_delay_min * 60
    ):
        for key, zone in zones.items():
            if zone.get("quick_fun") in AWAY_SOURCE_PRESETS and (
                key not in previous_presets
            ):
                actions.append(
                    {
                        "zone_key": key,
                        "preset": away_preset,
                        "temp_set": None,
                        "reason": "assenza",
                        "previous": {
                            "preset": zone.get("quick_fun"),
                            "temp_set": zone.get("temp_set"),
                        },
                    }
                )
    return actions


# ---------------------------------------------------------- zone copy

def resolve_zone(
    zones: dict[str, dict[str, Any]], reference: str
) -> str | None:
    """Resolve a zone by key, exact name, or slugified name."""
    ref = str(reference or "").strip()
    if ref in zones:
        return ref
    lowered = ref.lower()
    for key, zone in zones.items():
        if str(zone.get("name", "")).lower() == lowered:
            return key
    slug = _slug(ref)
    matches = [
        key for key, zone in zones.items() if _slug(zone.get("name", "")) == slug
    ]
    return matches[0] if len(matches) == 1 else None


def plan_zone_copy(
    zones: dict[str, dict[str, Any]],
    source_ref: str,
    target_refs: list[str],
    *,
    include_preset: bool = True,
    include_setpoint: bool = True,
    min_temp_c: float = 5,
    max_temp_c: float = 30,
    max_targets: int = 20,
) -> dict[str, Any]:
    """Validate and preview copying mode/setpoint between zones.

    The known Caleffi cloud API does not expose the weekly schedule,
    so this copies the programming state Home Assistant can see and
    write through the verified zone endpoint: quick function and
    setpoint. Schedule-like fields in the raw payload are reported
    as a warning, never silently claimed as copied.
    """
    errors: list[str] = []
    warnings: list[str] = []
    if not include_preset and not include_setpoint:
        errors.append("Niente da copiare: preset e setpoint entrambi esclusi")
    source_key = resolve_zone(zones, source_ref)
    if source_key is None:
        errors.append(f"Zona sorgente non trovata o ambigua: {source_ref!r}")
    if not target_refs:
        errors.append("Nessuna zona di destinazione")
    if len(target_refs or []) > max_targets:
        errors.append(f"Troppe destinazioni (max {max_targets})")
    source = zones.get(source_key) if source_key else None
    preset = source.get("quick_fun") if source else None
    temp_set = source.get("temp_set") if source else None
    if source is not None:
        raw = source.get("raw") or {}
        present = [k for k in SCHEDULE_KEYS if k in raw]
        if present:
            warnings.append(
                "La programmazione settimanale non è esposta dall'API "
                f"nota (campi {', '.join(present)} presenti ma non "
                "copiati): vengono copiati solo modo e setpoint"
            )
        if include_preset and not preset:
            errors.append("Modo (quick function) sorgente sconosciuto")
        if include_setpoint:
            if temp_set is None:
                errors.append("Setpoint sorgente sconosciuto")
            elif not min_temp_c <= float(temp_set) <= max_temp_c:
                errors.append(
                    f"Setpoint sorgente fuori intervallo "
                    f"({min_temp_c}-{max_temp_c} °C): {temp_set}"
                )
        if preset in OFF_PRESETS and include_preset:
            warnings.append(
                "La sorgente è spenta: le destinazioni verranno spente"
            )
    actions: list[dict[str, Any]] = []
    seen: set[str] = set()
    for ref in target_refs or []:
        key = resolve_zone(zones, ref)
        if key is None:
            errors.append(f"Zona di destinazione non trovata o ambigua: {ref!r}")
            continue
        if key == source_key:
            errors.append("La sorgente non può essere anche destinazione")
            continue
        if key in seen:
            warnings.append(f"Destinazione duplicata ignorata: {ref!r}")
            continue
        seen.add(key)
        zone = zones[key]
        changed = (
            (include_preset and zone.get("quick_fun") != preset)
            or (include_setpoint and zone.get("temp_set") != temp_set)
        )
        actions.append(
            {
                "zone_key": key,
                "zona": zone.get("name"),
                "da": {
                    "preset": zone.get("quick_fun"),
                    "temp_set": zone.get("temp_set"),
                },
                "a": {
                    "preset": preset if include_preset else zone.get("quick_fun"),
                    "temp_set": temp_set
                    if include_setpoint
                    else zone.get("temp_set"),
                },
                "modificata": bool(changed),
            }
        )
    return {
        "ok": not errors,
        "errori": errors,
        "avvisi": warnings,
        "sorgente": (
            {"zone_key": source_key, "zona": source.get("name"),
             "preset": preset, "temp_set": temp_set}
            if source
            else None
        ),
        "azioni": actions,
    }
