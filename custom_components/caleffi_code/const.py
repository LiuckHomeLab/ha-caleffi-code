"""Constants for the Caleffi CODE integration."""

DOMAIN = "caleffi_code"
NAME = "Caleffi CODE"
VERSION = "0.1.15"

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
