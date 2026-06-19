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
from homeassistant.const import (
    CONCENTRATION_BECQUERELS_PER_CUBIC_METER,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import protocol as proto
from .const import DOMAIN
from .coordinator import RadonEyeConfigEntry, RadonEyeCoordinator


@dataclass(frozen=True, kw_only=True)
class RadonEyeSensor(SensorEntityDescription):
    """Describes a RadonEye sensor and how to read it off a RadonReading."""

    value_fn: Callable[[proto.RadonReading], float | int | None]


def _round_bq(value: float | None) -> float | None:
    return None if value is None else round(value, 2)


# Radon is reported in the device's canonical Bq/m³ with the RADON device class,
# so Home Assistant converts to pCi/L for users who prefer it (rather than us
# hard-coding one unit). suggested_display_precision keeps Bq tidy.
SENSORS: tuple[RadonEyeSensor, ...] = (
    RadonEyeSensor(
        key="radon",
        translation_key="radon",
        device_class=SensorDeviceClass.RADON,
        native_unit_of_measurement=CONCENTRATION_BECQUERELS_PER_CUBIC_METER,
        suggested_display_precision=0,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda r: _round_bq(r.radon_bq),
    ),
    RadonEyeSensor(
        key="radon_1day",
        translation_key="radon_1day",
        device_class=SensorDeviceClass.RADON,
        native_unit_of_measurement=CONCENTRATION_BECQUERELS_PER_CUBIC_METER,
        suggested_display_precision=0,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda r: _round_bq(r.radon_day_bq),
    ),
    RadonEyeSensor(
        key="radon_1month",
        translation_key="radon_1month",
        device_class=SensorDeviceClass.RADON,
        native_unit_of_measurement=CONCENTRATION_BECQUERELS_PER_CUBIC_METER,
        suggested_display_precision=0,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda r: _round_bq(r.radon_month_bq),
    ),
    RadonEyeSensor(
        key="radon_peak",
        translation_key="radon_peak",
        device_class=SensorDeviceClass.RADON,
        native_unit_of_measurement=CONCENTRATION_BECQUERELS_PER_CUBIC_METER,
        suggested_display_precision=0,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda r: _round_bq(r.radon_peak_bq),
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
