"""Config flow and options flow tests."""

from types import SimpleNamespace
from unittest.mock import patch

import pytest
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import CONF_ADDRESS
from homeassistant.data_entry_flow import FlowResultType

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.deye_ble.const import (
    CONF_CLOUD_BREAK,
    CONF_CONNECTION_MODE,
    CONF_POLL_INTERVAL,
    DOMAIN,
    MIN_POLL_INTERVAL,
    MODE_ALWAYS_CONNECTED,
)

ADDRESS = "AA:BB:CC:DD:EE:FF"
VALIDATE = "custom_components.deye_ble.config_flow._async_validate_device"
DISCOVERED = "custom_components.deye_ble.config_flow.bluetooth.async_discovered_service_info"


def _info(address, name="AP_TEST"):
    return SimpleNamespace(
        address=address, name=name, rssi=-60, device=SimpleNamespace(name=name)
    )


async def _start_user(hass):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )


async def test_manual_address_is_validated(hass):
    with patch(DISCOVERED, return_value=[]):
        result = await _start_user(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_ADDRESS: "not-a-mac"}
        )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_ADDRESS: "invalid_address"}


async def test_manual_address_creates_entry(hass):
    with patch(DISCOVERED, return_value=[]), patch(VALIDATE):
        result = await _start_user(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_ADDRESS: ADDRESS.lower()}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_ADDRESS] == ADDRESS
    assert result["result"].unique_id == ADDRESS


async def test_cannot_connect(hass):
    with patch(DISCOVERED, return_value=[]), patch(VALIDATE, side_effect=OSError):
        result = await _start_user(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_ADDRESS: ADDRESS}
        )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_configured_devices_are_not_listed(hass):
    MockConfigEntry(domain=DOMAIN, unique_id=ADDRESS, data={CONF_ADDRESS: ADDRESS}).add_to_hass(hass)
    other = "11:22:33:44:55:66"
    with patch(DISCOVERED, return_value=[_info(ADDRESS), _info(other, "AP_OTHER")]):
        result = await _start_user(hass)
    schema = result["data_schema"].schema
    listed = next(v for k, v in schema.items() if k == CONF_ADDRESS)
    assert list(listed.container) == [other]


async def test_options_flow_limits_and_selector(hass):
    entry = MockConfigEntry(domain=DOMAIN, unique_id=ADDRESS, data={CONF_ADDRESS: ADDRESS})
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM

    too_fast = {
        CONF_CONNECTION_MODE: MODE_ALWAYS_CONNECTED,
        CONF_POLL_INTERVAL: MIN_POLL_INTERVAL - 1,
        CONF_CLOUD_BREAK: 0,
    }
    with pytest.raises(vol.Invalid):
        result["data_schema"](too_fast)

    ok = {**too_fast, CONF_POLL_INTERVAL: MIN_POLL_INTERVAL}
    result = await hass.config_entries.options.async_configure(result["flow_id"], ok)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_POLL_INTERVAL] == MIN_POLL_INTERVAL
