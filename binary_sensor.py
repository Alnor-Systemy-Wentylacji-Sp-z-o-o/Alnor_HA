"""Binary sensor platform for the Alnor integration."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import AlnorCoordinator
from .entity import AlnorRfEntity

PARALLEL_UPDATES = 0

COMMON_BINARY_SENSORS: tuple[BinarySensorEntityDescription, ...] = (
    BinarySensorEntityDescription(
        key="rf_status",
        translation_key="rf_communication_error",
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    BinarySensorEntityDescription(
        key="fault_status",
        translation_key="fault",
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    BinarySensorEntityDescription(
        key="value_error_status",
        translation_key="value_error",
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
)

VMD_BINARY_SENSORS: tuple[BinarySensorEntityDescription, ...] = (
    BinarySensorEntityDescription(
        key="filter_dirty",
        translation_key="filter_dirty",
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    BinarySensorEntityDescription(
        key="defrost",
        translation_key="defrost",
        device_class=BinarySensorDeviceClass.RUNNING,
    ),
)

CO2_BINARY_SENSORS: tuple[BinarySensorEntityDescription, ...] = (
    BinarySensorEntityDescription(
        key="co2_sensor_error",
        translation_key="co2_sensor_error",
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
)

HUMIDITY_BINARY_SENSORS: tuple[BinarySensorEntityDescription, ...] = (
    BinarySensorEntityDescription(
        key="humidity_sensor_error",
        translation_key="humidity_sensor_error",
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Alnor binary sensors."""
    coordinator: AlnorCoordinator = entry.runtime_data
    entities: list[BinarySensorEntity] = []
    for uid, device in coordinator.data.get("devices", {}).items():
        if not device.get("supported"):
            continue
        device_type = device.get("device_type")
        if device_type in {"vms_co2_sensor", "humidity_sensor"}:
            entities.extend(
                AlnorRfBinarySensor(coordinator, uid, description)
                for description in COMMON_BINARY_SENSORS
            )
        if device_type == "vmd":
            entities.extend(
                AlnorRfBinarySensor(coordinator, uid, description)
                for description in VMD_BINARY_SENSORS
            )
        elif device_type == "vms_co2_sensor":
            entities.extend(
                AlnorRfBinarySensor(coordinator, uid, description)
                for description in CO2_BINARY_SENSORS
            )
        elif device_type == "humidity_sensor":
            entities.extend(
                AlnorRfBinarySensor(coordinator, uid, description)
                for description in HUMIDITY_BINARY_SENSORS
            )
    async_add_entities(entities)


class AlnorRfBinarySensor(AlnorRfEntity, BinarySensorEntity):
    """Represent a binary state from an Alnor RF device."""

    entity_description: BinarySensorEntityDescription

    def __init__(
        self,
        coordinator: AlnorCoordinator,
        uid: int,
        description: BinarySensorEntityDescription,
    ) -> None:
        super().__init__(coordinator, uid, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        """Return the binary state."""
        value = self.coordinator.data["devices"].get(self.uid, {}).get(
            self.entity_description.key
        )
        return None if value is None else bool(value)
