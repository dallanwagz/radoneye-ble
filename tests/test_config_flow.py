"""Config-flow tests for RadonEye BLE.

Requires the Home Assistant test harness; skipped during standalone protocol
runs. Targets 100% config-flow coverage (Core Bronze requirement): bluetooth
discovery success, already-configured abort, unsupported abort, user-step
no-devices, and user-step success.
"""

from unittest.mock import patch

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.config_entries import SOURCE_BLUETOOTH, SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.radoneye.const import DOMAIN

ADDRESS = "AA:BB:CC:DD:EE:FF"


async def test_bluetooth_discovery_confirm(hass, radoneye_service_info):
    """A discovered RadonEye is set up after user confirmation."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=radoneye_service_info
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == ADDRESS


async def test_bluetooth_discovery_already_configured(hass, radoneye_service_info):
    """A second discovery of the same address aborts."""
    MockConfigEntry(domain=DOMAIN, unique_id=ADDRESS).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=radoneye_service_info
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_bluetooth_discovery_not_supported(hass):
    """A non-RadonEye advertisement aborts as not_supported."""
    from tests.conftest import _service_info

    info = _service_info(name="Some Other Device")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=info
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "not_supported"


async def test_user_step_no_devices(hass):
    """The user step aborts when nothing is discovered."""
    with patch(
        "custom_components.radoneye.config_flow.async_discovered_service_info",
        return_value=[],
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_devices_found"


async def test_user_step_success(hass, radoneye_service_info):
    """The user can pick a discovered device and set it up."""
    with patch(
        "custom_components.radoneye.config_flow.async_discovered_service_info",
        return_value=[radoneye_service_info],
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        assert result["type"] is FlowResultType.FORM
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"address": ADDRESS}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == ADDRESS
