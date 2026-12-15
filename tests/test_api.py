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
    encode_temperature,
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

if __name__ == "__main__":
    test_temperature_scale()
    test_quick_fun_map()
    test_parse_zone()
    test_refresh_on_401()
    test_relogin_when_refresh_fails()
    test_merge_zones_partial()
    test_heating_debouncer()
    print("all tests passed")
