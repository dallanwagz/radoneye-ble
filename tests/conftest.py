"""Fixtures for RadonEye tests.

These tests require the Home Assistant test harness
(`pytest-homeassistant-custom-component`). The pure-protocol tests in
test_protocol.py run without it.
"""

import importlib.util

import pytest

# Only register the HA test plugin when it's installed, so the pure-protocol
# tests still run in a bare environment. In the Core test suite the plugin is
# always present.
if importlib.util.find_spec("pytest_homeassistant_custom_component") is not None:
    pytest_plugins = ["pytest_homeassistant_custom_component"]

try:  # only available inside the HA test harness
    from homeassistant.components.bluetooth import BluetoothServiceInfoBleak

    _HAVE_HA = True
except ImportError:  # pragma: no cover - standalone protocol-only runs
    _HAVE_HA = False


if _HAVE_HA:

    @pytest.fixture(autouse=True)
    def auto_enable_custom_integrations(enable_custom_integrations):
        """Enable loading the custom `radoneye` integration in tests."""
        yield


def _service_info(name: str = "FR:RU22101030159", address: str = "AA:BB:CC:DD:EE:FF"):
    """Build a minimal BluetoothServiceInfoBleak for the given device."""
    from unittest.mock import MagicMock

    return BluetoothServiceInfoBleak(
        name=name,
        address=address,
        rssi=-50,
        manufacturer_data={},
        service_data={},
        service_uuids=["00001523-0000-1000-8000-00805f9b34fb"],
        source="local",
        device=MagicMock(),
        advertisement=MagicMock(),
        connectable=True,
        time=0,
        tx_power=-127,
    )


@pytest.fixture
def radoneye_service_info():
    """A discovered RadonEye (new generation)."""
    if not _HAVE_HA:
        pytest.skip("requires Home Assistant test harness")
    return _service_info()
