"""Constants for the Caleffi CODE integration."""

DOMAIN = "caleffi_code"
NAME = "Caleffi CODE"
VERSION = "0.1.12"

API_BASE_URL = "https://connect.caleffi.com/api/v4/"
APP_VERSION = "1.5.1"
TOKEN_LIFESPAN_SEC = 3600

CONF_SCAN_INTERVAL_MIN = "scan_interval_min"
DEFAULT_SCAN_INTERVAL_MIN = 5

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
