"""Pure tests for parsing, mapping and refresh logic (no HA needed)."""

import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock

sys.path.insert(0, str(Path(__file__).parents[1] / "custom_components"))

# Stub Home Assistant modules pulled in by the package __init__ so the
# pure API logic can be tested without a HA installation.
import types  # noqa: E402
from unittest.mock import MagicMock  # noqa: E402

for _name in [
    "voluptuous",
    "homeassistant",
    "homeassistant.config_entries",
    "homeassistant.const",
    "homeassistant.core",
    "homeassistant.helpers",
    "homeassistant.helpers.config_validation",
    "homeassistant.helpers.aiohttp_client",
    "homeassistant.helpers.update_coordinator",
    "homeassistant.helpers.storage",
    "homeassistant.util",
    "homeassistant.util.dt",
    "homeassistant.exceptions",
]:
    sys.modules.setdefault(_name, MagicMock())
sys.modules["homeassistant.helpers.config_validation"].config_entry_only_config_schema = (
    lambda domain: {}
)
_aiohttp = types.ModuleType("aiohttp")
_aiohttp.ClientSession = object
_aiohttp.ClientError = type("ClientError", (Exception,), {})
_aiohttp.ClientSSLError = type("ClientSSLError", (_aiohttp.ClientError,), {})
sys.modules.setdefault("aiohttp", _aiohttp)
from caleffi_code.api import (  # noqa: E402
    CaleffiClient,
    alarm_bitmask,
    decode_alarms,
    encode_temperature,
    extract_devices,
    parse_battery,
    parse_device,
    parse_temperature,
    parse_zone,
)
from caleffi_code.const import QUICK_FUN_BY_NAME, QUICK_FUN_BY_VALUE  # noqa: E402


def test_temperature_scale():
    assert parse_temperature(205) == 20.5
    assert parse_temperature(210) == 21.0
    assert parse_temperature(20.5) == 20.5
    assert parse_temperature(None) is None
    assert parse_temperature("x") is None
    assert encode_temperature(21.0) == 210
    assert encode_temperature(20.5) == 205


def test_quick_fun_map():
    assert QUICK_FUN_BY_VALUE[0] == "auto"
    assert QUICK_FUN_BY_VALUE[4] == "off"
    assert QUICK_FUN_BY_VALUE[5] == "party"
    assert QUICK_FUN_BY_NAME["manual"] == 3
    assert QUICK_FUN_BY_NAME["forced_off"] == 7


def test_parse_zone():
    zone = parse_zone(
        {
            "zone": 3,
            "name": "Sala cucina",
            "temp_room": 205,
            "temp_set": 210,
            "quick_function": 0,
            "alarms": [],
            "dev_count": 2,
        },
        "SN123",
    )
    assert zone["zone_id"] == "3"
    assert zone["temp_room"] == 20.5
    assert zone["temp_set"] == 21.0
    assert zone["quick_fun"] == "auto"
    assert zone["alarms"] == []

    zone2 = parse_zone(
        {"id": "a", "room": "Bagno", "temp_room": 19.0,
         "quick_function": {"quick_fun": 4}, "warnings": ["batteria"]},
        "SN9",
    )
    assert zone2["name"] == "Bagno"
    assert zone2["quick_fun"] == "off"
    assert zone2["alarms"] == ["batteria"]


def test_refresh_on_401():
    client = CaleffiClient(session=None, email="a@b.c", password="x")
    client._token = "old"
    client._refresh_token = "refresh"
    calls = []

    async def fake_raw(method, path, **kwargs):
        calls.append((method, path))
        if len(calls) == 1:
            return 401, {}
        return 200, {"ok": True}

    client._request_raw = fake_raw
    client._refresh = AsyncMock(return_value=True)
    result = asyncio.run(client.request("GET", "code"))
    assert result == {"ok": True}
    assert client._refresh.await_count == 1
    assert len(calls) == 2


def test_relogin_when_refresh_fails():
    client = CaleffiClient(session=None, email="a@b.c", password="x")
    client._token = "old"
    calls = []

    async def fake_raw(method, path, **kwargs):
        calls.append(path)
        return (401, {}) if len(calls) == 1 else (200, [1])

    client._request_raw = fake_raw
    client._refresh = AsyncMock(return_value=False)
    client.login = AsyncMock()
    result = asyncio.run(client.request("GET", "code"))
    assert result == [1]
    assert client.login.await_count == 1




def test_merge_zones_partial():
    from caleffi_code.state import merge_zones

    prev = {
        "SN_1": {"name": "Sala", "quick_fun": "auto", "alarms": ["x"],
                 "alarms_known": True},
        "SN_2": {"name": "Bagno", "quick_fun": "off", "alarms": [],
                 "alarms_known": True},
    }
    # Empty poll keeps everything, incomplete.
    zones, complete = merge_zones(prev, {})
    assert zones == prev and complete is False
    # Zone dropped + quick/alarms missing: hold last known.
    fresh = {"SN_1": {"name": "Sala", "quick_fun": None, "alarms": [],
                      "alarms_known": False}}
    zones, complete = merge_zones(prev, fresh)
    assert complete is False
    assert zones["SN_1"]["quick_fun"] == "auto"
    assert zones["SN_1"]["alarms"] == ["x"]
    assert zones["SN_2"]["quick_fun"] == "off"
    # Complete poll replaces.
    fresh = {
        "SN_1": {"name": "Sala", "quick_fun": "off", "alarms": [],
                 "alarms_known": True},
        "SN_2": {"name": "Bagno", "quick_fun": "off", "alarms": [],
                 "alarms_known": True},
    }
    zones, complete = merge_zones(prev, fresh)
    assert complete is True
    assert zones["SN_1"]["quick_fun"] == "off"


def test_active_zones_only_real_heat_demand():
    from caleffi_code.state import active_zone_names, zone_is_heating

    zones = {
        # Screenshot regression: Auto, room above target, radiator off.
        "sala": {"name": "Sala / Cucina", "quick_fun": "auto",
                 "temp_room": 20.2, "temp_set": 18.0},
        "camera": {"name": "Camera", "quick_fun": "auto",
                   "temp_room": 17.6, "temp_set": 18.0},
        "bagno": {"name": "Bagno", "quick_fun": "auto",
                  "temp_room": 18.4, "temp_set": 18.0},
        "off": {"name": "Lavanderia", "quick_fun": "forced_off",
                "temp_room": 14.8, "temp_set": 20.0},
        "unknown": {"name": "Studio", "quick_fun": "auto",
                    "temp_room": None, "temp_set": 20.0},
        "summer": {"name": "Taverna", "quick_fun": "auto", "summer": True,
                   "temp_room": 15.0, "temp_set": 20.0},
    }
    assert zone_is_heating(zones["sala"]) is False
    assert active_zone_names(zones) == ["Camera"]


def test_heating_debouncer():
    from caleffi_code.state import HeatingDebouncer

    d = HeatingDebouncer(hold_seconds=60)
    assert d.observe(False, 0) is False  # first accepted
    assert d.observe(True, 100) is False  # transient starts
    assert d.observe(False, 110) is False  # 10s pulse killed
    assert d.observe(True, 200) is False
    assert d.observe(True, 259) is False
    assert d.observe(True, 260) is True  # held 60s
    assert d.observe(False, 300) is True
    assert d.observe(False, 361) is False


def test_parse_device_battery():
    dev = parse_device(
        {"name": "Testina 1", "type": "valve", "serial": "S1",
         "duid": "D1", "battery": 42.5, "alarms": ["low"],
         "rssi_gateway": -70, "firmware_version": "1.2"},
        "SN1", "3", "Bagno P.Terra",
    )
    assert dev["key"] == "SN1_3_D1"
    assert dev["battery"] == 42.5
    assert dev["type_label"] == "valvola"
    assert dev["zone_name"] == "Bagno P.Terra"
    # Null battery stays unknown, device still parsed.
    dev2 = parse_device(
        {"name": "Sensore", "code_temperature_probe": "x",
         "battery": None},
        "SN1", "3", "Bagno",
    )
    assert dev2["battery"] is None
    assert dev2["type_label"] == "sensore"
    # Unknown numeric type keeps raw code, no label invented.
    dev3 = parse_device({"name": "X", "type": 7, "battery": 130},
                        "SN1", "1", "Sala")
    assert dev3["type"] == 7 and dev3["type_label"] is None
    assert dev3["battery"] == 100.0  # clamped
    assert parse_battery("x") is None
    assert parse_battery(-5) == 0.0


def test_extract_devices_shapes():
    assert len(extract_devices([{"name": "a"}])) == 1
    assert len(extract_devices({"devices": [{"name": "a"}]})) == 1
    nested = [{"name": "gw", "children": [{"name": "v1"}, {"name": "v2"}]}]
    assert [d["name"] for d in extract_devices(nested)] == ["gw", "v1", "v2"]
    assert extract_devices(None) == []


def test_merge_devices_partial():
    from caleffi_code.state import merge_devices

    prev = {"k1": {"battery": 30.0, "alarms": ["low"],
                   "alarms_known": True},
            "k2": {"battery": 80.0, "alarms": [], "alarms_known": True}}
    # Empty poll (endpoint failed) holds everything.
    assert merge_devices(prev, {}) == prev
    # Null battery + missing alarms + dropped device: hold last known.
    fresh = {"k1": {"battery": None, "alarms": [], "alarms_known": False}}
    merged = merge_devices(prev, fresh)
    assert merged["k1"]["battery"] == 30.0
    assert merged["k1"]["alarms"] == ["low"]
    assert merged["k2"]["battery"] == 80.0
    # Real new value wins.
    fresh = {"k1": {"battery": 25.0, "alarms": [], "alarms_known": True}}
    assert merge_devices(prev, fresh)["k1"]["battery"] == 25.0
    # Missing RSSI in a partial poll holds last known values.
    prev = {"k1": {"battery": 90.0, "rssi_gateway": 65, "rssi_sensor": 80}}
    fresh = {"k1": {"battery": 89.0, "rssi_gateway": None,
                    "rssi_sensor": None}}
    merged = merge_devices(prev, fresh)
    assert merged["k1"]["rssi_gateway"] == 65
    assert merged["k1"]["rssi_sensor"] == 80


def test_battery_naming():
    from caleffi_code.state import battery_object_id, battery_sensor_name

    assert battery_sensor_name("Bagno P.Terra", "Testina 1") == \
        "Batteria Bagno P.Terra Testina 1"
    assert battery_object_id("Bagno P.Terra", "Testina 1") == \
        "caleffi_bagno_p_terra_testina_1_batteria"
    # Zone already in device name: no duplication.
    assert battery_sensor_name("Sala", "Sala sensore") == \
        "Batteria Sala sensore"
    assert battery_object_id("Sala", "Sala sensore") == \
        "caleffi_sala_sensore_batteria"


def test_alarm_decoding_and_type_codes():
    # Live type codes 2026-12-16: 1 valve, 2 sensor pro, 3 sensor.
    for code, label in [(1, "valvola"), (2, "sensore pro"), (3, "sensore")]:
        dev = parse_device({"name": "X", "type": code}, "SN", "1", "Sala")
        assert dev["type_label"] == label
    assert decode_alarms(0x8000, "valvola") == [
        "comunicazione con il gateway assente"]
    assert decode_alarms(0x0002 | 0x0100, "valvola") == [
        "batteria scarica", "clip mancante"]
    assert decode_alarms(0x0008, "sensore") == [
        "guasto sonda temperatura"]
    assert decode_alarms(0x0001, "termostato") == ["guasto batteria"]
    # Unknown bit stays hex, never invented.
    assert decode_alarms(0x0200, "valvola") == [
        "allarme sconosciuto (0x0200)"]
    assert decode_alarms(0) == [] and decode_alarms([]) == []
    assert alarm_bitmask(32768) == 0x8000
    assert alarm_bitmask([2, 4]) == 6


def test_device_alert_tracker():
    from caleffi_code.state import DeviceAlertTracker, device_rssi

    def dev(battery, rssi_gw=None, rssi_sensor=None, zone="Bagno", name="Testina"):
        return {"battery": battery, "rssi_gateway": rssi_gw,
                "rssi_sensor": rssi_sensor, "zone_name": zone,
                "name": name, "type_label": "valvola"}

    # Weakest positive RSSI wins; null/invalid/negative ignored.
    assert device_rssi(dev(90, 80, 65)) == 65
    assert device_rssi(dev(90, None, "x")) is None
    assert device_rssi(dev(90, -70, None)) is None

    tracker = DeviceAlertTracker(hysteresis=5)
    # Baseline: already-low devices listed, never "new" (restart).
    alerts = tracker.observe(
        {"a": dev(25, 60), "b": dev(90, 100, name="Sensore")}, 30, 70
    )
    assert alerts["baseline"] is True
    assert [e["key"] for e in alerts["battery"]] == ["a"]
    assert [e["key"] for e in alerts["rssi"]] == ["a"]
    assert alerts["new_battery"] == [] and alerts["new_rssi"] == []
    assert alerts["battery"][0]["dispositivo"] == "Bagno Testina"
    # Same state again: no repeat notification.
    alerts = tracker.observe(
        {"a": dev(24, 59), "b": dev(90, 100, name="Sensore")}, 30, 70
    )
    assert alerts["new_battery"] == [] and alerts["new_rssi"] == []
    # Hysteresis: 33% / RSSI 73 still in alert, not cleared, not new.
    alerts = tracker.observe(
        {"a": dev(33, 73), "b": dev(90, 100, name="Sensore")}, 30, 70
    )
    assert [e["key"] for e in alerts["battery"]] == ["a"]
    assert [e["key"] for e in alerts["rssi"]] == ["a"]
    assert alerts["new_battery"] == [] and alerts["new_rssi"] == []
    # Clears above threshold + hysteresis; another device enters.
    alerts = tracker.observe(
        {"a": dev(40, 90), "b": dev(20, 65, name="Sensore")}, 30, 70
    )
    assert [e["key"] for e in alerts["battery"]] == ["b"]
    assert [e["key"] for e in alerts["new_battery"]] == ["b"]
    assert [e["key"] for e in alerts["new_rssi"]] == ["b"]
    # Unknown battery/RSSI never alerts.
    alerts = tracker.observe({"c": dev(None, None)}, 30, 70)
    assert alerts["battery"] == [] and alerts["rssi"] == []


if __name__ == "__main__":
    test_temperature_scale()
    test_quick_fun_map()
    test_parse_zone()
    test_refresh_on_401()
    test_relogin_when_refresh_fails()
    test_merge_zones_partial()
    test_active_zones_only_real_heat_demand()
    test_heating_debouncer()
    test_parse_device_battery()
    test_extract_devices_shapes()
    test_merge_devices_partial()
    test_battery_naming()
    test_alarm_decoding_and_type_codes()
    test_device_alert_tracker()
    print("all tests passed")
