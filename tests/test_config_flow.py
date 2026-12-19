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
