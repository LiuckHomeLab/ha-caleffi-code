"""Constants for the Caleffi CODE integration."""

DOMAIN = "caleffi_code"
NAME = "Caleffi CODE"
VERSION = "0.2.0"

API_BASE_URL = "https://connect.caleffi.com/api/v4/"
APP_VERSION = "1.5.1"
TOKEN_LIFESPAN_SEC = 3600

CONF_SCAN_INTERVAL_MIN = "scan_interval_min"
DEFAULT_SCAN_INTERVAL_MIN = 5
CONF_BATTERY_THRESHOLD = "battery_threshold"
DEFAULT_BATTERY_THRESHOLD = 30
CONF_RSSI_THRESHOLD = "rssi_threshold"
DEFAULT_RSSI_THRESHOLD = 70
CONF_NOTIFY_SERVICE = "notify_service"
DEFAULT_NOTIFY_SERVICE = ""
# A device already in alert clears only above threshold + hysteresis,
# so values hovering around the threshold do not re-notify every poll.
ALERT_HYSTERESIS = 5

# Battery/RSSI trend forecast (persistent samples in HA storage).
CONF_FORECAST_HORIZON_DAYS = "forecast_horizon_days"
DEFAULT_FORECAST_HORIZON_DAYS = 30
CONF_TREND_MIN_SPAN_DAYS = "trend_min_span_days"
DEFAULT_TREND_MIN_SPAN_DAYS = 7
CONF_TREND_MIN_SAMPLES = "trend_min_samples"
DEFAULT_TREND_MIN_SAMPLES = 5
CONF_TREND_RETENTION_DAYS = "trend_retention_days"
DEFAULT_TREND_RETENTION_DAYS = 180
# Minimum decline that counts as degrading (per day).
BATTERY_MIN_SLOPE_PER_DAY = 0.05  # %/day
RSSI_MIN_SLOPE_PER_DAY = 0.1  # RSSI points/day
BATTERY_RESET_JUMP = 10  # % upward jump = battery replaced

# Open-window detection from temperature drop.
CONF_WINDOW_ENABLED = "window_enabled"
DEFAULT_WINDOW_ENABLED = True
CONF_WINDOW_DROP_C = "window_drop_c"
DEFAULT_WINDOW_DROP_C = 1.5
CONF_WINDOW_MINUTES = "window_minutes"
DEFAULT_WINDOW_MINUTES = 15
CONF_WINDOW_REQUIRE_HEATING = "window_require_heating"
DEFAULT_WINDOW_REQUIRE_HEATING = True

# Away / pre-heat automation. Disabled by default, no personal
# entity defaults: presence, weather and return-time entities are
# chosen by the user in the options.
CONF_PREHEAT_ENABLED = "preheat_enabled"
DEFAULT_PREHEAT_ENABLED = False
CONF_PRESENCE_ENTITY = "presence_entity"
CONF_WEATHER_ENTITY = "weather_entity"
CONF_RETURN_TIME_ENTITY = "return_time_entity"
CONF_AWAY_DELAY_MIN = "away_delay_min"
DEFAULT_AWAY_DELAY_MIN = 30
CONF_AWAY_PRESET = "away_preset"
DEFAULT_AWAY_PRESET = "eco"
AWAY_PRESETS = ["eco", "holiday", "off"]
CONF_PREHEAT_LEAD_MIN = "preheat_lead_min"
DEFAULT_PREHEAT_LEAD_MIN = 45
CONF_PREHEAT_LEAD_PER_DEGREE = "preheat_lead_per_degree"
DEFAULT_PREHEAT_LEAD_PER_DEGREE = 5
CONF_PREHEAT_REF_OUTDOOR_C = "preheat_ref_outdoor_c"
DEFAULT_PREHEAT_REF_OUTDOOR_C = 5
CONF_PREHEAT_MAX_LEAD_MIN = "preheat_max_lead_min"
DEFAULT_PREHEAT_MAX_LEAD_MIN = 180
CONF_COMFORT_TEMP_C = "comfort_temp_c"
DEFAULT_COMFORT_TEMP_C = 0  # 0 = resume schedule (auto)
CONF_MAX_TEMP_C = "max_temp_c"
DEFAULT_MAX_TEMP_C = 23
CONF_FROST_TEMP_C = "frost_temp_c"
DEFAULT_FROST_TEMP_C = 5

SERVICE_COPY_ZONE_SETTINGS = "copy_zone_settings"
EVENT_WINDOW_OPENED = "caleffi_code_window_opened"

# Quick function values from the official app (it.wical.model.QuickFun):
# AUTO=0 ECO=1 HOLIDAY=2 MANUAL=3 OFF=4 PARTY=5 CLEANING=6 FORCED_OFF=7
QUICK_FUN_BY_VALUE = {
    0: "auto",
    1: "eco",
    2: "holiday",
    3: "manual",
    4: "off",
    5: "party",
    6: "cleaning",
    7: "forced_off",
}
QUICK_FUN_BY_NAME = {name: value for value, name in QUICK_FUN_BY_VALUE.items()}
# Presets exposed in Home Assistant (party is the app "Boost").
PRESET_MODES = ["auto", "eco", "holiday", "manual", "party", "cleaning"]
OFF_PRESETS = {"off", "forced_off"}

PLATFORMS = ["binary_sensor", "climate", "select", "sensor"]

# Device type labels (best effort: the cloud "type" codes are not
# documented; unknown codes stay raw in the sensor attributes).
DEVICE_TYPE_LABELS = {
    "valve": "valvola",
    "valf": "valvola",
    "code_valf": "valvola",
    "sensor": "sensore",
    "probe": "sensore",
    "temperature_probe": "sensore",
    "code_temperature_probe": "sensore",
    "sensor_pro": "sensore pro",
    "pro_sensor": "sensore pro",
    "thermostat": "termostato",
    "programmable_thermostat": "termostato",
    "code_programmable_thermostat": "termostato",
}

# Device type codes verified live 2026-12-16 (17 devices):
# 1 = valve head (Termosifone*), 2 = sensor pro, 3 = sensor.
DEVICE_TYPE_LABELS.update({"1": "valvola", "2": "sensore pro", "3": "sensore"})

# Alarm bitmask descriptions from the official app strings
# (values-it/strings.xml device_error_* in com.caleffi.code APK).
# Bits not listed here stay as hex, never invented.
ALARM_DESCRIPTIONS_VALVE = {
    0x0001: "errore azzeramento",
    0x0002: "batteria scarica",
    0x0004: "batteria quasi scarica",
    0x0008: "guasto sonda ambiente",
    0x0010: "guasto sonda radiatore",
    0x0020: "errore di memoria",
    0x0040: "guasto radiofrequenza",
    0x0080: "comunicazione con il gateway assente",
    0x0100: "clip mancante",
    0x8000: "comunicazione con il gateway assente",
}
ALARM_DESCRIPTIONS_SENSOR = {
    0x0002: "batteria scarica",
    0x0004: "batteria quasi scarica",
    0x0008: "guasto sonda temperatura",
    0x0020: "errore di memoria",
    0x0040: "guasto radiofrequenza",
    0x0080: "comunicazione con il gateway assente",
    0x8000: "comunicazione con il gateway assente",
}
# Programmable thermostat (7200) bits b00-b08 from app strings.
ALARM_DESCRIPTIONS_THERMOSTAT = {
    0x0001: "guasto batteria",
    0x0002: "manomissione",
    0x0004: "guasto sonda ambiente",
    0x0008: "guasto sonda radiatore",
    0x0010: "errore di memoria interna",
    0x0020: "errore di comunicazione radio",
    0x0040: "errore data e ora",
    0x0080: "errore scrittura storico",
    0x0100: "errore calendario",
}
