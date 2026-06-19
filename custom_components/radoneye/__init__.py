"""The RadonEye BLE integration."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import RadonEyeConfigEntry, RadonEyeCoordinator

PLATFORMS: list[Platform] = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: RadonEyeConfigEntry) -> bool:
    """Set up RadonEye from a config entry."""
    address: str = entry.unique_id  # the BLE MAC, set in the config flow
    coordinator = RadonEyeCoordinator(hass, entry, address, entry.title)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: RadonEyeConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
