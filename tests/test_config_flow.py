"""Regression test: optional entity fields must not default to "".

Home Assistant's EntitySelector rejects an empty string as an invalid
entity ID; with ``vol.Optional(key, default="")`` the options flow
failed to load at all (400 Bad Request, seen live on v0.2.0). Entity
fields must pre-fill via ``suggested_value`` only when a value is
stored, and have no default otherwise.
"""

from pathlib import Path

SOURCE = (
    Path(__file__).parents[1]
    / "custom_components/caleffi_code/config_flow.py"
).read_text()


def test_entity_options_have_no_empty_default():
    for key in (
        "CONF_PRESENCE_ENTITY",
        "CONF_WEATHER_ENTITY",
        "CONF_RETURN_TIME_ENTITY",
    ):
        assert f"opt_entity({key})" in SOURCE
        assert f"opt({key})" not in SOURCE


def test_opt_entity_uses_suggested_value_only_when_set():
    assert 'description={"suggested_value": current}' in SOURCE
    assert "if current:" in SOURCE


def test_number_without_unit_omits_unit_of_measurement():
    # Regression (v0.2.0/v0.2.1): the RSSI threshold field called
    # _number(0, 150) without a unit, which passed
    # unit_of_measurement=None into NumberSelectorConfig. HA's
    # selector config schema expects a string there, so building
    # the options schema raised vol.Invalid and the options flow
    # failed to load with 400 Bad Request. The key must be omitted
    # when there is no unit.
    assert "unit_of_measurement=unit" not in SOURCE
    assert 'config["unit_of_measurement"] = unit' in SOURCE
    assert "if unit is not None:" in SOURCE
