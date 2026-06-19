"""Diagnostics support for RadonEye BLE."""

from __future__ import annotations

import dataclasses
from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import RadonEyeConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: RadonEyeConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data
    reading = coordinator.data
    return {
        "address": coordinator.address,
        "name": coordinator.device_name,
        "legacy_generation": coordinator._legacy,  # noqa: SLF001
        "reading": dataclasses.asdict(reading) if reading else None,
    }
