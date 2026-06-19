"""Sensor platform for RadonEye BLE."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import protocol as proto
from .const import DOMAIN
from .coordinator import RadonEyeConfigEntry, RadonEyeCoordinator

# pCi/L is the unit HA uses for radon; the device's canonical Bq/m³ is converted
# in protocol.RadonReading. We surface pCi/L to match HA's RADON device class.
PICOCURIES = "pCi/L"


@dataclass(frozen=True, kw_only=True)
class RadonEyeSensor(SensorEntityDescription):
    """Describes a RadonEye sensor and how to read it off a RadonReading."""

    value_fn: Callable[[proto.RadonReading], float | int | None]


SENSORS: tuple[RadonEyeSensor, ...] = (
    RadonEyeSensor(
        key="radon",
        translation_key="radon",
        device_class=SensorDeviceClass.RADON,
        native_unit_of_measurement=PICOCURIES,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda r: r.radon_pci,
    ),
    RadonEyeSensor(
        key="radon_1day",
        translation_key="radon_1day",
        device_class=SensorDeviceClass.RADON,
        native_unit_of_measurement=PICOCURIES,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda r: r.radon_day_pci,
    ),
    RadonEyeSensor(
        key="radon_1month",
        translation_key="radon_1month",
        device_class=SensorDeviceClass.RADON,
        native_unit_of_measurement=PICOCURIES,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda r: r.radon_month_pci,
    ),
    RadonEyeSensor(
        key="radon_peak",
        translation_key="radon_peak",
        device_class=SensorDeviceClass.RADON,
        native_unit_of_measurement=PICOCURIES,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda r: r.radon_peak_pci,
    ),
    RadonEyeSensor(
        key="uptime",
        translation_key="uptime",
        native_unit_of_measurement=UnitOfTime.MINUTES,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_registry_enabled_default=False,
        value_fn=lambda r: r.uptime_minutes,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RadonEyeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up RadonEye sensors from a config entry."""
    coordinator = entry.runtime_data
    async_add_entities(
        RadonEyeSensorEntity(coordinator, description) for description in SENSORS
    )


class RadonEyeSensorEntity(CoordinatorEntity[RadonEyeCoordinator], SensorEntity):
    """A single RadonEye sensor."""

    entity_description: RadonEyeSensor
    _attr_has_entity_name = True

    def __init__(
        self, coordinator: RadonEyeCoordinator, description: RadonEyeSensor
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.address}_{description.key}"
        self._attr_device_info = DeviceInfo(
            connections={("bluetooth", coordinator.address)},
            identifiers={(DOMAIN, coordinator.address)},
            name=coordinator.device_name,
            manufacturer="Ecosense",
            model="RadonEye RD200",
            sw_version=(coordinator.data.sw_version if coordinator.data else None),
            hw_version=(coordinator.data.hw_version if coordinator.data else None),
        )

    @property
    def native_value(self) -> float | int | None:
        """Return the sensor value."""
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)
