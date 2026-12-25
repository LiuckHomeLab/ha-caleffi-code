"""Data coordinator for Caleffi CODE."""

from __future__ import annotations

import logging
import time
from datetime import datetime, time as dt_time, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import CaleffiAuthError, CaleffiClient, CaleffiError
from .const import (
    ALERT_HYSTERESIS,
    BATTERY_MIN_SLOPE_PER_DAY,
    BATTERY_RESET_JUMP,
    CONF_AWAY_DELAY_MIN,
    CONF_AWAY_PRESET,
    CONF_BATTERY_THRESHOLD,
    CONF_COMFORT_TEMP_C,
    CONF_FORECAST_HORIZON_DAYS,
    CONF_FROST_TEMP_C,
    CONF_MAX_TEMP_C,
    CONF_NOTIFY_SERVICE,
    CONF_PREHEAT_ENABLED,
    CONF_PREHEAT_LEAD_MIN,
    CONF_PREHEAT_LEAD_PER_DEGREE,
    CONF_PREHEAT_MAX_LEAD_MIN,
    CONF_PREHEAT_REF_OUTDOOR_C,
    CONF_PRESENCE_ENTITY,
    CONF_RETURN_TIME_ENTITY,
    CONF_RSSI_THRESHOLD,
    CONF_SCAN_INTERVAL_MIN,
    CONF_TREND_MIN_SAMPLES,
    CONF_TREND_MIN_SPAN_DAYS,
    CONF_TREND_RETENTION_DAYS,
    CONF_WEATHER_ENTITY,
    CONF_WINDOW_DROP_C,
    CONF_WINDOW_ENABLED,
    CONF_WINDOW_MINUTES,
    CONF_WINDOW_REQUIRE_HEATING,
    DEFAULT_AWAY_DELAY_MIN,
    DEFAULT_AWAY_PRESET,
    DEFAULT_BATTERY_THRESHOLD,
    DEFAULT_COMFORT_TEMP_C,
    DEFAULT_FORECAST_HORIZON_DAYS,
    DEFAULT_FROST_TEMP_C,
    DEFAULT_MAX_TEMP_C,
    DEFAULT_NOTIFY_SERVICE,
    DEFAULT_PREHEAT_ENABLED,
    DEFAULT_PREHEAT_LEAD_MIN,
    DEFAULT_PREHEAT_LEAD_PER_DEGREE,
    DEFAULT_PREHEAT_MAX_LEAD_MIN,
    DEFAULT_PREHEAT_REF_OUTDOOR_C,
    DEFAULT_RSSI_THRESHOLD,
    DEFAULT_SCAN_INTERVAL_MIN,
    DEFAULT_TREND_MIN_SAMPLES,
    DEFAULT_TREND_MIN_SPAN_DAYS,
    DEFAULT_TREND_RETENTION_DAYS,
    DEFAULT_WINDOW_DROP_C,
    DEFAULT_WINDOW_ENABLED,
    DEFAULT_WINDOW_MINUTES,
    DEFAULT_WINDOW_REQUIRE_HEATING,
    DOMAIN,
    EVENT_WINDOW_OPENED,
    QUICK_FUN_BY_NAME,
    RSSI_MIN_SLOPE_PER_DAY,
)
from .logic import (
    WindowOpenDetector,
    analyze_trend,
    plan_climate_actions,
    plan_zone_copy,
    record_sample,
)
from .state import (
    DeviceAlertTracker,
    device_rssi,
    merge_devices,
    merge_zones,
    zone_is_heating,
)

_LOGGER = logging.getLogger(__name__)


class CaleffiCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Poll all gateways and their zones."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, client: CaleffiClient
    ) -> None:
        minutes = entry.options.get(
            CONF_SCAN_INTERVAL_MIN, DEFAULT_SCAN_INTERVAL_MIN
        )
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(minutes=max(1, int(minutes))),
        )
        self.entry = entry
        self.client = client
        self._alert_tracker = DeviceAlertTracker(ALERT_HYSTERESIS)
        self._store: Store = Store(
            hass, 1, f"{DOMAIN}_{entry.entry_id}_trends"
        )
        # Persistent state (loaded by async_load_store before first poll).
        self._samples: dict[str, dict[str, list[list[float]]]] = {}
        self._previous_presets: dict[str, dict[str, Any]] = {}
        self._away_since: float | None = None
        self._preheat_done_for: float | None = None
        self._frost_active: set[str] = set()
        self._window_detectors: dict[str, WindowOpenDetector] = {}
        self._automation_running = False

    async def async_load_store(self) -> None:
        """Load persistent trend samples and automation memory."""
        try:
            data = await self._store.async_load() or {}
        except Exception:  # noqa: BLE001 - corrupt store must not block setup
            _LOGGER.exception("Archivio trend Caleffi non leggibile, riparto vuoto")
            data = {}
        samples = data.get("samples")
        try:
            self._parse_store_samples(samples)
        except Exception:  # noqa: BLE001 - malformed store: start empty
            _LOGGER.exception("Campioni trend Caleffi malformati, riparto vuoto")
            self._samples = {}
        if isinstance(data.get("previous_presets"), dict):
            self._previous_presets = data["previous_presets"]
        self._away_since = data.get("away_since")
        self._preheat_done_for = data.get("preheat_done_for")
        self._frost_active = set(data.get("frost_active") or [])

    def _store_data(self) -> dict[str, Any]:
        return {
            "samples": self._samples,
            "previous_presets": self._previous_presets,
            "away_since": self._away_since,
            "preheat_done_for": self._preheat_done_for,
            "frost_active": sorted(self._frost_active),
        }

    def _schedule_store_save(self) -> None:
        self._store.async_delay_save(self._store_data, 60)

    async def async_save_store(self) -> None:
        await self._store.async_save(self._store_data())

    def _parse_store_samples(self, samples: Any) -> None:
        if not isinstance(samples, dict):
            self._samples = {}
            return
        self._samples = {
            str(k): {
                metric: [
                    [float(ts), float(v)]
                    for ts, v in (series or [])
                    if isinstance(series, list)
                ]
                for metric, series in (value or {}).items()
                if metric in ("battery", "rssi")
            }
            for k, value in samples.items()
            if isinstance(value, dict)
        }

    def _option_number(self, key: str, default: float) -> float:
        try:
            return float(self.entry.options.get(key, default))
        except (TypeError, ValueError):
            return float(default)

    def _option_bool(self, key: str, default: bool) -> bool:
        value = self.entry.options.get(key, default)
        return value if isinstance(value, bool) else bool(value)

    def _option_text(self, key: str) -> str:
        return str(self.entry.options.get(key) or "").strip()

    # ---------------------------------------------------------- trends
    def _update_trends(
        self, devices: dict[str, dict[str, Any]], now: float
    ) -> dict[str, Any]:
        retention = self._option_number(
            CONF_TREND_RETENTION_DAYS, DEFAULT_TREND_RETENTION_DAYS
        )
        common = {
            "min_samples": int(
                self._option_number(
                    CONF_TREND_MIN_SAMPLES, DEFAULT_TREND_MIN_SAMPLES
                )
            ),
            "min_span_days": self._option_number(
                CONF_TREND_MIN_SPAN_DAYS, DEFAULT_TREND_MIN_SPAN_DAYS
            ),
            "horizon_days": self._option_number(
                CONF_FORECAST_HORIZON_DAYS, DEFAULT_FORECAST_HORIZON_DAYS
            ),
        }
        battery_threshold = self._option_number(
            CONF_BATTERY_THRESHOLD, DEFAULT_BATTERY_THRESHOLD
        )
        rssi_threshold = self._option_number(
            CONF_RSSI_THRESHOLD, DEFAULT_RSSI_THRESHOLD
        )
        trends: dict[str, dict[str, Any]] = {}
        changed = False
        for key, device in devices.items():
            series = self._samples.setdefault(key, {"battery": [], "rssi": []})
            battery = device.get("battery")
            changed |= record_sample(
                series.setdefault("battery", []),
                now,
                float(battery) if battery is not None else None,
                retention_days=retention,
            )
            changed |= record_sample(
                series.setdefault("rssi", []),
                now,
                device_rssi(device),
                retention_days=retention,
            )
            trends[key] = {
                "battery": analyze_trend(
                    series["battery"],
                    threshold=battery_threshold,
                    min_slope_per_day=BATTERY_MIN_SLOPE_PER_DAY,
                    reset_jump=BATTERY_RESET_JUMP,
                    **common,
                ),
                "rssi": analyze_trend(
                    series["rssi"],
                    threshold=rssi_threshold,
                    min_slope_per_day=RSSI_MIN_SLOPE_PER_DAY,
                    **common,
                ),
            }
        if changed:
            self._schedule_store_save()
        replacing = []
        degrading = []
        for key, trend in trends.items():
            device = devices.get(key) or {}
            label = " ".join(
                str(x) for x in (device.get("zone_name"), device.get("name")) if x
            ).strip()
            battery_trend = trend["battery"]
            if battery_trend["entro_orizzonte"]:
                replacing.append(
                    {
                        "dispositivo": label,
                        "batteria": battery_trend["valore_attuale"],
                        "giorni_stimati": battery_trend["giorni_stimati"],
                        "stato": battery_trend["stato"],
                    }
                )
            rssi_trend = trend["rssi"]
            if rssi_trend["stato"] in ("in_calo", "sotto_soglia"):
                degrading.append(
                    {
                        "dispositivo": label,
                        "rssi": rssi_trend["valore_attuale"],
                        "pendenza_al_giorno": rssi_trend["pendenza_al_giorno"],
                        "giorni_stimati": rssi_trend["giorni_stimati"],
                    }
                )
        replacing.sort(
            key=lambda e: (
                e["giorni_stimati"] is None,
                e["giorni_stimati"] or 0,
            )
        )
        return {
            "devices": trends,
            "da_sostituire": replacing,
            "rssi_in_degrado": degrading,
            "orizzonte_giorni": common["horizon_days"],
        }

    # ---------------------------------------------------------- window
    def _update_window(
        self, zones: dict[str, dict[str, Any]], now: float
    ) -> dict[str, dict[str, Any]]:
        if not self._option_bool(CONF_WINDOW_ENABLED, DEFAULT_WINDOW_ENABLED):
            self._window_detectors.clear()
            return {
                key: {"aperta": False, "abilitata": False} for key in zones
            }
        states: dict[str, dict[str, Any]] = {}
        for key, zone in zones.items():
            detector = self._window_detectors.get(key)
            if detector is None:
                detector = WindowOpenDetector(
                    drop_c=self._option_number(
                        CONF_WINDOW_DROP_C, DEFAULT_WINDOW_DROP_C
                    ),
                    window_minutes=self._option_number(
                        CONF_WINDOW_MINUTES, DEFAULT_WINDOW_MINUTES
                    ),
                    require_heating=self._option_bool(
                        CONF_WINDOW_REQUIRE_HEATING,
                        DEFAULT_WINDOW_REQUIRE_HEATING,
                    ),
                )
                self._window_detectors[key] = detector
            heating = zone_is_heating(zone)
            opened = detector.observe(now, zone.get("temp_room"), heating)
            if opened:
                self.hass.bus.async_fire(
                    EVENT_WINDOW_OPENED,
                    {
                        "zone_key": key,
                        "zona": zone.get("name"),
                        "temperatura": zone.get("temp_room"),
                        "temperatura_prima": detector.baseline,
                        "calo": detector.last_drop,
                    },
                )
            states[key] = {
                "aperta": detector.is_open,
                "abilitata": True,
                "calo": detector.last_drop,
                "temperatura_prima": detector.baseline,
                "aperta_dal": detector.opened_at,
            }
        return states

    # ---------------------------------------------- away / pre-heat
    def _presence(self) -> str | None:
        entity_id = self._option_text(CONF_PRESENCE_ENTITY)
        if not entity_id:
            return None
        state = self.hass.states.get(entity_id)
        if state is None:
            return "unknown"
        value = str(state.state).lower()
        if value in ("home", "on", "true"):
            return "home"
        if value in ("not_home", "away", "off", "false"):
            return "away"
        return "unknown"

    def _outdoor_temp(self) -> float | None:
        entity_id = self._option_text(CONF_WEATHER_ENTITY)
        if not entity_id:
            return None
        state = self.hass.states.get(entity_id)
        if state is None:
            return None
        raw = state.attributes.get("temperature", state.state)
        try:
            return float(raw)
        except (TypeError, ValueError):
            return None

    def _return_ts(self, now: float) -> float | None:
        entity_id = self._option_text(CONF_RETURN_TIME_ENTITY)
        if not entity_id:
            return None
        state = self.hass.states.get(entity_id)
        if state is None:
            return None
        parsed = dt_util.parse_datetime(str(state.state))
        if parsed is not None:
            return parsed.timestamp()
        # input_datetime with time only: today, or tomorrow if past
        # by more than the pre-heat grace window.
        try:
            tod = dt_time.fromisoformat(str(state.state))
        except ValueError:
            return None
        local_now = dt_util.now()
        candidate = datetime.combine(local_now.date(), tod, local_now.tzinfo)
        if candidate.timestamp() < now - 30 * 60:
            candidate += timedelta(days=1)
        return candidate.timestamp()

    def _plan_automation(
        self, zones: dict[str, dict[str, Any]], now: float
    ) -> list[dict[str, Any]]:
        if not self._option_bool(
            CONF_PREHEAT_ENABLED, DEFAULT_PREHEAT_ENABLED
        ):
            return []
        presence = self._presence()
        if presence == "away" and self._away_since is None:
            self._away_since = now
            self._schedule_store_save()
        elif presence == "home" and self._away_since is not None:
            self._away_since = None
            self._schedule_store_save()
        frost_temp = self._option_number(
            CONF_FROST_TEMP_C, DEFAULT_FROST_TEMP_C
        )
        warmed = {
            key
            for key in self._frost_active
            if (zones.get(key) or {}).get("temp_room") is not None
            and zones[key]["temp_room"] > frost_temp + 1.5
        }
        if warmed:
            self._frost_active -= warmed
            self._schedule_store_save()
        return plan_climate_actions(
            enabled=True,
            now=now,
            zones=zones,
            presence=presence,
            away_since=self._away_since,
            previous_presets=self._previous_presets,
            return_ts=self._return_ts(now),
            outdoor_temp=self._outdoor_temp(),
            preheat_done_for=self._preheat_done_for,
            frost_active=set(self._frost_active),
            away_delay_min=self._option_number(
                CONF_AWAY_DELAY_MIN, DEFAULT_AWAY_DELAY_MIN
            ),
            away_preset=self._option_text(CONF_AWAY_PRESET)
            or DEFAULT_AWAY_PRESET,
            base_lead_min=self._option_number(
                CONF_PREHEAT_LEAD_MIN, DEFAULT_PREHEAT_LEAD_MIN
            ),
            lead_per_degree_min=self._option_number(
                CONF_PREHEAT_LEAD_PER_DEGREE,
                DEFAULT_PREHEAT_LEAD_PER_DEGREE,
            ),
            ref_outdoor_c=self._option_number(
                CONF_PREHEAT_REF_OUTDOOR_C, DEFAULT_PREHEAT_REF_OUTDOOR_C
            ),
            max_lead_min=self._option_number(
                CONF_PREHEAT_MAX_LEAD_MIN, DEFAULT_PREHEAT_MAX_LEAD_MIN
            ),
            comfort_temp_c=self._option_number(
                CONF_COMFORT_TEMP_C, DEFAULT_COMFORT_TEMP_C
            ),
            max_temp_c=self._option_number(
                CONF_MAX_TEMP_C, DEFAULT_MAX_TEMP_C
            ),
            frost_temp_c=frost_temp,
        )

    async def _async_apply_automation(
        self,
        actions: list[dict[str, Any]],
        zones: dict[str, dict[str, Any]],
        now: float,
    ) -> None:
        if self._automation_running or not actions:
            return
        self._automation_running = True
        try:
            for action in actions:
                zone = zones.get(action["zone_key"])
                if not zone:
                    continue
                preset = action.get("preset")
                if preset not in QUICK_FUN_BY_NAME:
                    continue
                try:
                    await self.client.async_set_zone(
                        zone["code_sn"],
                        zone["zone_id"],
                        temp_set_c=action.get("temp_set"),
                        quick_fun_value=QUICK_FUN_BY_NAME[preset],
                    )
                except CaleffiError as err:
                    _LOGGER.warning(
                        "Automazione Caleffi (%s) zona %s non applicata: %s",
                        action.get("reason"),
                        zone.get("name"),
                        err,
                    )
                    continue
                reason = action.get("reason")
                if reason == "assenza" and action.get("previous"):
                    self._previous_presets[action["zone_key"]] = action[
                        "previous"
                    ]
                elif reason == "rientro":
                    self._previous_presets.pop(action["zone_key"], None)
                elif reason == "pre_riscaldamento":
                    self._preheat_done_for = self._return_ts(now)
                    self._previous_presets.pop(action["zone_key"], None)
                elif reason == "antigelo":
                    self._frost_active.add(action["zone_key"])
            # Zones changed by hand while away are not restored later.
            if self._presence() == "home":
                self._previous_presets.clear()
            self._schedule_store_save()
            await self.async_request_refresh()
        finally:
            self._automation_running = False

    # ------------------------------------------------------ zone copy
    async def async_copy_zone_settings(
        self,
        source_zone: str,
        target_zones: list[str],
        *,
        dry_run: bool = True,
        include_preset: bool = True,
        include_setpoint: bool = True,
    ) -> dict[str, Any]:
        """Preview (dry-run default) or copy mode/setpoint between zones."""
        zones = (self.data or {}).get("zones") or {}
        plan = plan_zone_copy(
            zones,
            source_zone,
            list(target_zones or []),
            include_preset=include_preset,
            include_setpoint=include_setpoint,
        )
        plan["dry_run"] = dry_run
        plan["eseguita"] = False
        if dry_run:
            return plan
        if not plan["ok"]:
            raise HomeAssistantError(
                "Copia zona non eseguita: " + "; ".join(plan["errori"])
            )
        for action in plan["azioni"]:
            if not action["modificata"]:
                continue
            zone = zones[action["zone_key"]]
            await self.client.async_set_zone(
                zone["code_sn"],
                zone["zone_id"],
                temp_set_c=action["a"]["temp_set"] if include_setpoint else None,
                quick_fun_value=(
                    QUICK_FUN_BY_NAME[action["a"]["preset"]]
                    if include_preset
                    else None
                ),
            )
        plan["eseguita"] = True
        await self.async_request_refresh()
        return plan

    async def _async_notify_new_alerts(self, alerts: dict[str, Any]) -> None:
        """One aggregated notification for devices newly in alert."""
        if alerts.get("baseline"):
            return
        lines: list[str] = []
        for entry in alerts.get("new_battery") or []:
            lines.append(
                f"Batteria {entry['dispositivo']}: {entry['valore']:.0f}%"
            )
        for entry in alerts.get("new_rssi") or []:
            lines.append(
                f"Segnale {entry['dispositivo']}: RSSI {entry['valore']:.0f}"
            )
        if not lines:
            return
        service = str(
            self.entry.options.get(CONF_NOTIFY_SERVICE, DEFAULT_NOTIFY_SERVICE)
            or ""
        ).strip()
        if not service:
            return
        domain, dot, name = service.partition(".")
        if not dot or not domain or not name:
            _LOGGER.warning(
                "Servizio notifica Caleffi non valido: %s", service
            )
            return
        try:
            await self.hass.services.async_call(
                domain,
                name,
                {
                    "title": "⚠️ Caleffi: batteria o segnale da controllare",
                    "message": "\n".join(lines),
                },
                blocking=False,
            )
        except Exception:  # noqa: BLE001 - notification must not break polling
            _LOGGER.exception("Notifica avvisi Caleffi non inviata")

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            gateways = await self.client.async_get_gateways()
            zones: dict[str, dict[str, Any]] = {}
            for gateway in gateways:
                for zone in await self.client.async_get_zones(gateway["code_sn"]):
                    zones[f"{zone['code_sn']}_{zone['zone_id']}"] = zone
            for gateway in gateways:
                gateway["quick_fun_value"] = (
                    await self.client.async_get_gateway_quick(gateway["code_sn"])
                )
            if not gateways:
                raise UpdateFailed("Nessun gateway nella risposta Caleffi")
            previous = (self.data or {}).get("zones")
            zones, complete = merge_zones(previous, zones)
            if not complete:
                _LOGGER.debug(
                    "Poll Caleffi parziale: mantengo ultimi valori noti"
                )
            # Battery telemetry per zone device. A failing device
            # endpoint must not break zone data: hold last known.
            devices: dict[str, dict[str, Any]] = {}
            for zone in zones.values():
                try:
                    found = await self.client.async_get_devices(
                        zone["code_sn"], zone["zone_id"], zone.get("name", "")
                    )
                except CaleffiError as err:
                    _LOGGER.debug(
                        "Dispositivi zona %s non letti: %s",
                        zone.get("name"),
                        err,
                    )
                    continue
                for device in found:
                    devices[device["key"]] = device
            devices = merge_devices(
                (self.data or {}).get("devices"), devices
            )
            alerts = self._alert_tracker.observe(
                devices,
                self._option_number(
                    CONF_BATTERY_THRESHOLD, DEFAULT_BATTERY_THRESHOLD
                ),
                self._option_number(CONF_RSSI_THRESHOLD, DEFAULT_RSSI_THRESHOLD),
            )
            await self._async_notify_new_alerts(alerts)
            now = time.time()
            trends = self._update_trends(devices, now)
            window = self._update_window(zones, now)
            actions = self._plan_automation(zones, now)
            if actions:
                self.hass.async_create_task(
                    self._async_apply_automation(actions, zones, now)
                )
            return {
                "gateways": gateways,
                "zones": zones,
                "devices": devices,
                "alerts": alerts,
                "complete": complete,
                "trends": trends,
                "window": window,
            }
        except CaleffiAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except CaleffiError as err:
            raise UpdateFailed(str(err)) from err
