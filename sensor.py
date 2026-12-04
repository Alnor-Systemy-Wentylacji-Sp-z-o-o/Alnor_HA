"""Sensor platform for the Alnor integration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONCENTRATION_PARTS_PER_MILLION,
    PERCENTAGE,
    REVOLUTIONS_PER_MINUTE,
    UnitOfTemperature,
    UnitOfTime,
    UnitOfVolumeFlowRate,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import AlnorCoordinator
from .entity import AlnorHubEntity, AlnorRfEntity

from .pyalnor.modes import (BINDING_STATES, ERROR_STATES, MODE_STATES)
from .pyalnor.devices import FAN_STEERING_TAG, FLOW_STEERING_METHODS

PARALLEL_UPDATES = 0

FAN_STEERING_STATES = {
    0: "demand_pwm",
    1: "flow_scroll_modbus",
    2: "flow_pwm",
    3: "constant_pressure_pwm",
    4: "flow_pwm_flow",
}


MODE_OPTIONS = [
    "off",
    "low",
    "medium",
    "high",
    "low_temporary",
    "medium_temporary",
    "high_temporary",
    "away",
    "boost",
    "auto",
    "unrecognized",
]


ERROR_OPTIONS = [
    "none",
    "unspecified",
    "emergency_stop",
    "supply_fan",
    "sensor_x22",
    "sensor_x23",
    "sensor_x21",
    "sensor_x20",
    "fan_2",
    "binding_active",
    "identify_active",
    "unrecognized",
]


BINDING_OPTIONS = [
    "idle",
    "outgoing_waiting",
    "outgoing_success",
    "incoming_waiting",
    "incoming_success",
    "no_response",
    "incompatible",
    "device_list_full",
    "invalid_uid",
    "failed_104",
    "failed_105",
    "aborted",
    "failed_201",
    "unrecognized",
]


@dataclass(frozen=True, kw_only=True)
class AlnorSensorEntityDescription(SensorEntityDescription):
    """Describe an Alnor sensor entity."""

    value_fn: Callable[[dict[str, Any]], Any] | None = None


def _enum_value(mapping: dict[int, str], value: Any) -> str:
    """Map a numeric protocol value to a stable translated enum state."""
    try:
        numeric = int(value)
    except (TypeError, ValueError):
        return "unrecognized"
    return mapping.get(numeric, "unrecognized")


VMD_SENSORS: tuple[AlnorSensorEntityDescription, ...] = (
    AlnorSensorEntityDescription(
        key="fan_steering_method",
        translation_key="fan_steering_method",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        entity_registry_visible_default=False,
        device_class=SensorDeviceClass.ENUM,
        options=[*FAN_STEERING_STATES.values(), "unrecognized", "reading", "read_failed"],
        value_fn=lambda data: (
            ("read_failed" if data.get("steering_read_status") == "failed" else "reading")
            if data.get("fan_steering_method") is None
            else _enum_value(FAN_STEERING_STATES, data["fan_steering_method"])
        ),
    ),
    AlnorSensorEntityDescription(
        key="actual_mode",
        translation_key="actual_mode",
        device_class=SensorDeviceClass.ENUM,
        options=MODE_OPTIONS,
        value_fn=lambda data: _enum_value(MODE_STATES, data.get("actual_mode")),
    ),
    AlnorSensorEntityDescription(
        key="exhaust_fan",
        translation_key="exhaust_fan",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    AlnorSensorEntityDescription(
        key="supply_fan",
        translation_key="supply_fan",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    AlnorSensorEntityDescription(
        key="error_code",
        translation_key="error_code",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    AlnorSensorEntityDescription(
        key="error_description",
        translation_key="error_description",
        device_class=SensorDeviceClass.ENUM,
        options=ERROR_OPTIONS,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: _enum_value(ERROR_STATES, data.get("error_code")),
    ),
    AlnorSensorEntityDescription(
        key="timer_remaining",
        translation_key="timer_remaining",
        native_unit_of_measurement=UnitOfTime.MINUTES,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    AlnorSensorEntityDescription(
        key="indoor_temperature",
        translation_key="indoor_temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    AlnorSensorEntityDescription(
        key="outdoor_temperature",
        translation_key="outdoor_temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    AlnorSensorEntityDescription(
        key="exhaust_temperature",
        translation_key="exhaust_temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    AlnorSensorEntityDescription(
        key="supply_temperature",
        translation_key="supply_temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    AlnorSensorEntityDescription(
        key="preheater_demand",
        translation_key="preheater_demand",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    AlnorSensorEntityDescription(
        key="bypass_position",
        translation_key="bypass_position",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    AlnorSensorEntityDescription(
        key="indoor_humidity",
        translation_key="indoor_humidity",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    AlnorSensorEntityDescription(
        key="supply_flow",
        translation_key="supply_flow",
        native_unit_of_measurement=UnitOfVolumeFlowRate.CUBIC_METERS_PER_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    AlnorSensorEntityDescription(
        key="exhaust_flow",
        translation_key="exhaust_flow",
        native_unit_of_measurement=UnitOfVolumeFlowRate.CUBIC_METERS_PER_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    AlnorSensorEntityDescription(
        key="air_quality",
        translation_key="air_quality",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    AlnorSensorEntityDescription(
        key="co2",
        translation_key="co2",
        native_unit_of_measurement=CONCENTRATION_PARTS_PER_MILLION,
        device_class=SensorDeviceClass.CO2,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    AlnorSensorEntityDescription(
        key="filter_days",
        translation_key="filter_days",
        native_unit_of_measurement=UnitOfTime.DAYS,
    ),
    AlnorSensorEntityDescription(
        key="filter_percent",
        translation_key="filter_percent",
        native_unit_of_measurement=PERCENTAGE,
    ),
    AlnorSensorEntityDescription(
        key="exhaust_rpm",
        translation_key="exhaust_rpm",
        native_unit_of_measurement=REVOLUTIONS_PER_MINUTE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    AlnorSensorEntityDescription(
        key="supply_rpm",
        translation_key="supply_rpm",
        native_unit_of_measurement=REVOLUTIONS_PER_MINUTE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
)

BATTERY_ONLY_SENSORS: tuple[AlnorSensorEntityDescription, ...] = (
    AlnorSensorEntityDescription(
        key="battery_status",
        translation_key="battery_status_raw",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
)

VMI_CO2_SENSORS: tuple[AlnorSensorEntityDescription, ...] = (
    AlnorSensorEntityDescription(
        key="co2",
        translation_key="co2",
        native_unit_of_measurement=CONCENTRATION_PARTS_PER_MILLION,
        device_class=SensorDeviceClass.CO2,
        state_class=SensorStateClass.MEASUREMENT,
    ),
)

VMS_CO2_SENSORS: tuple[AlnorSensorEntityDescription, ...] = (
    *VMI_CO2_SENSORS,
    AlnorSensorEntityDescription(
        key="ventilation_demand",
        translation_key="co2_ventilation_demand",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
)

HUMIDITY_SENSORS: tuple[AlnorSensorEntityDescription, ...] = (
    AlnorSensorEntityDescription(
        key="humidity",
        translation_key="humidity",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    AlnorSensorEntityDescription(
        key="temperature",
        translation_key="temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    AlnorSensorEntityDescription(
        key="dew_point",
        translation_key="dew_point",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    AlnorSensorEntityDescription(
        key="ventilation_demand",
        translation_key="humidity_ventilation_demand",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
)


COMMON_RF_DIAGNOSTIC_SENSORS: tuple[AlnorSensorEntityDescription, ...] = (
    AlnorSensorEntityDescription(
        key="current_uid",
        translation_key="rf_current_uid",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)


ZONING_SENSORS: tuple[AlnorSensorEntityDescription, ...] = (
    AlnorSensorEntityDescription(
        key="product_type_hex",
        translation_key="rf_product_type",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    AlnorSensorEntityDescription(
        key="firmware_version",
        translation_key="rf_firmware_version",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)

HUB_SENSORS: tuple[AlnorSensorEntityDescription, ...] = (
    AlnorSensorEntityDescription(
        key="firmware_version",
        translation_key="gateway_firmware_version",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    AlnorSensorEntityDescription(
        key="binding_status",
        translation_key="binding_status",
        device_class=SensorDeviceClass.ENUM,
        options=BINDING_OPTIONS,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda hub: _enum_value(
            BINDING_STATES, hub.get("binding_status")
        ),
    ),
    AlnorSensorEntityDescription(
        key="bound_count",
        translation_key="bound_device_count",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Alnor sensors."""
    coordinator: AlnorCoordinator = entry.runtime_data
    entities: list[SensorEntity] = [
        AlnorHubSensor(coordinator, description) for description in HUB_SENSORS
    ]
    for uid, device in coordinator.data.get("devices", {}).items():
        if not device.get("supported"):
            continue
        device_type = device.get("device_type")
        entities.extend(
            AlnorRfSensor(coordinator, uid, description)
            for description in COMMON_RF_DIAGNOSTIC_SENSORS
        )
        if device_type in {"vms_co2_sensor", "humidity_sensor"}:
            entities.extend(
                AlnorRfSensor(coordinator, uid, description)
                for description in BATTERY_ONLY_SENSORS
            )
        if device_type == "vmd":
            entities.extend(
                AlnorRfSensor(coordinator, uid, description)
                for description in VMD_SENSORS
            )
        elif device_type == "vmi_co2_sensor":
            entities.extend(
                AlnorRfSensor(coordinator, uid, description)
                for description in VMI_CO2_SENSORS
            )
        elif device_type == "vms_co2_sensor":
            entities.extend(
                AlnorRfSensor(coordinator, uid, description)
                for description in VMS_CO2_SENSORS
            )
        elif device_type == "humidity_sensor":
            entities.extend(
                AlnorRfSensor(coordinator, uid, description)
                for description in HUMIDITY_SENSORS
            )
        elif device_type == "zoning":
            entities.extend(
                AlnorRfSensor(coordinator, uid, description)
                for description in ZONING_SENSORS
            )
    async_add_entities(entities)


class AlnorHubSensor(AlnorHubEntity, SensorEntity):
    """Represent a BRDG diagnostic sensor."""

    entity_description: AlnorSensorEntityDescription

    def __init__(
        self,
        coordinator: AlnorCoordinator,
        description: AlnorSensorEntityDescription,
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        """Return the sensor state."""
        hub = self.coordinator.data["hub"]
        if self.entity_description.value_fn is not None:
            return self.entity_description.value_fn(hub)
        return hub.get(self.entity_description.key)


class AlnorRfSensor(AlnorRfEntity, SensorEntity):
    """Represent a sensor from an Alnor RF device."""

    entity_description: AlnorSensorEntityDescription

    def __init__(
        self,
        coordinator: AlnorCoordinator,
        uid: int,
        description: AlnorSensorEntityDescription,
    ) -> None:
        super().__init__(coordinator, uid, description.key)
        self.entity_description = description

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Show the same confirmed tag value used to choose the setting units."""
        if self.entity_description.key != "fan_steering_method":
            return None
        data = self.coordinator.data.get("devices", {}).get(self.uid, {})
        raw = data.get("fan_steering_method")
        known = raw in FAN_STEERING_STATES
        return {
            "setting_tag": FAN_STEERING_TAG,
            "raw_value": raw,
            "cf_detected": raw in FLOW_STEERING_METHODS if known else None,
            "settings_unit": ("m³/h" if raw in FLOW_STEERING_METHODS else "%") if known else None,
            "read_status": data.get("steering_read_status", "reading"),
            "read_attempts": data.get("steering_read_attempts", 0),
            "last_error": data.get("settings_read_error"),
            "failed_tag": data.get("settings_failed_tag"),
        }

    @property
    def native_value(self) -> Any:
        """Return the sensor state."""
        data = self.coordinator.data["devices"].get(self.uid, {})
        optimistic = self.coordinator.filter_reset_optimistic.get(self.uid, {})
        if self.entity_description.key in optimistic:
            return optimistic[self.entity_description.key]
        if self.entity_description.value_fn is not None:
            return self.entity_description.value_fn(data)
        return data.get(self.entity_description.key)
