"""Number platform for Alnor VMD settings."""

from __future__ import annotations

import asyncio
import math
from dataclasses import dataclass

from homeassistant.components.number import NumberEntity, NumberEntityDescription, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfVolumeFlowRate
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import BOOST_EXHAUST_TAG, BOOST_SUPPLY_TAG
from .coordinator import AlnorCoordinator
from .entity import AlnorRfEntity
from .pyalnor.devices import SPEED_REGISTERS, FLOW_SETTING_TAGS, FLOW_STEERING_METHODS

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class AlnorNumberEntityDescription(NumberEntityDescription):
    """Describe an editable VMD register or generic setting tag."""

    register: int | None = None
    tag: int | None = None
    minimum: float
    maximum: float
    step: float = 1.0


VMD_SPEED_SETTINGS: tuple[AlnorNumberEntityDescription, ...] = (
    AlnorNumberEntityDescription(
        key="standby_supply",
        translation_key="standby_supply",
        register=SPEED_REGISTERS["standby_supply"],
        minimum=0,
        maximum=40,
        entity_category=EntityCategory.CONFIG,
    ),
    AlnorNumberEntityDescription(
        key="standby_exhaust",
        translation_key="standby_exhaust",
        register=SPEED_REGISTERS["standby_exhaust"],
        minimum=0,
        maximum=40,
        entity_category=EntityCategory.CONFIG,
    ),
    AlnorNumberEntityDescription(
        key="low_supply",
        translation_key="low_supply",
        register=SPEED_REGISTERS["low_supply"],
        minimum=0,
        maximum=80,
        entity_category=EntityCategory.CONFIG,
    ),
    AlnorNumberEntityDescription(
        key="low_exhaust",
        translation_key="low_exhaust",
        register=SPEED_REGISTERS["low_exhaust"],
        minimum=0,
        maximum=80,
        entity_category=EntityCategory.CONFIG,
    ),
    AlnorNumberEntityDescription(
        key="medium_supply",
        translation_key="medium_supply",
        register=SPEED_REGISTERS["medium_supply"],
        minimum=0,
        maximum=100,
        entity_category=EntityCategory.CONFIG,
    ),
    AlnorNumberEntityDescription(
        key="medium_exhaust",
        translation_key="medium_exhaust",
        register=SPEED_REGISTERS["medium_exhaust"],
        minimum=10,
        maximum=100,
        entity_category=EntityCategory.CONFIG,
    ),
    AlnorNumberEntityDescription(
        key="high_supply",
        translation_key="high_supply",
        register=SPEED_REGISTERS["high_supply"],
        minimum=0,
        maximum=100,
        entity_category=EntityCategory.CONFIG,
    ),
    AlnorNumberEntityDescription(
        key="high_exhaust",
        translation_key="high_exhaust",
        register=SPEED_REGISTERS["high_exhaust"],
        minimum=10,
        maximum=100,
        entity_category=EntityCategory.CONFIG,
    ),
    AlnorNumberEntityDescription(
        key="boost_supply",
        translation_key="boost_supply",
        tag=BOOST_SUPPLY_TAG,
        minimum=0,
        maximum=100,
        step=0.5,
        entity_category=EntityCategory.CONFIG,
    ),
    AlnorNumberEntityDescription(
        key="boost_exhaust",
        translation_key="boost_exhaust",
        tag=BOOST_EXHAUST_TAG,
        minimum=0,
        maximum=100,
        step=0.5,
        entity_category=EntityCategory.CONFIG,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up editable VMD speed settings."""
    coordinator: AlnorCoordinator = entry.runtime_data
    entities: list[NumberEntity] = []
    for uid, device in coordinator.data.get("devices", {}).items():
        if not device.get("supported") or device.get("device_type") != "vmd":
            continue
        entities.extend(
            AlnorVmdSpeedNumber(coordinator, uid, description)
            for description in VMD_SPEED_SETTINGS
        )
    async_add_entities(entities)


class AlnorVmdSpeedNumber(AlnorRfEntity, NumberEntity):
    """Edit PWM percentages or confirmed CF flow tags for a VMD mode."""

    entity_description: AlnorNumberEntityDescription
    _attr_mode = NumberMode.BOX

    def __init__(
        self,
        coordinator: AlnorCoordinator,
        uid: int,
        description: AlnorNumberEntityDescription,
    ) -> None:
        super().__init__(coordinator, uid, description.key)
        self.entity_description = description
        self._attr_native_min_value = description.minimum
        self._attr_native_max_value = description.maximum
        self._attr_native_step = description.step
        self._optimistic_value: float | None = None
        self._confirm_task: asyncio.Task[None] | None = None

    @property
    def _device(self) -> dict:
        return (self.coordinator.data or {}).get("devices", {}).get(self.uid, {})

    @property
    def _is_flow(self) -> bool:
        return self._device.get("fan_steering_method") in FLOW_STEERING_METHODS

    @property
    def _flow_setting(self) -> dict:
        return self._device.get("flow_settings", {}).get(self.entity_description.key, {})

    @property
    def _absolute_flow_limit(self) -> float | None:
        value = self._device.get("absolute_maximum_flow")
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            return None
        return float(value)

    @property
    def native_unit_of_measurement(self) -> str:
        return UnitOfVolumeFlowRate.CUBIC_METERS_PER_HOUR if self._is_flow else PERCENTAGE

    @property
    def native_min_value(self) -> float:
        return float(self._flow_setting.get("minimum", 0)) if self._is_flow else self.entity_description.minimum

    @property
    def native_max_value(self) -> float:
        if self._is_flow:
            limit = self._absolute_flow_limit
            return min(float(self._flow_setting.get("maximum", 1000)), limit) if limit is not None else 0
        return self.entity_description.maximum

    @property
    def native_step(self) -> float:
        return float(self._flow_setting.get("step", 0.1)) if self._is_flow else self.entity_description.step

    @property
    def available(self) -> bool:
        """Wait for steering detection and CF limits before permitting writes."""
        return bool(super().available and self._device.get("fan_steering_method") is not None
                    and (not self._is_flow or (self._flow_setting and self._absolute_flow_limit is not None
                                              and self.native_max_value >= self.native_min_value)))

    @property
    def extra_state_attributes(self) -> dict[str, int | float | bool | None] | None:
        """Expose the protocol tag for generic Boost settings."""
        if self._is_flow:
            return {"setting_tag": FLOW_SETTING_TAGS[self.entity_description.key],
                    "readback_confirmed": bool(self._flow_setting)}
        if self.entity_description.tag is None:
            return None
        current = self.coordinator.data.get("devices", {}).get(self.uid, {}).get(
            self.entity_description.key
        )
        return {
            "setting_tag": self.entity_description.tag,
            "readback_confirmed": current is not None,
        }

    @property
    def native_value(self) -> float | None:
        """Return the current setting value."""
        if self._optimistic_value is not None:
            return self._optimistic_value
        if self._is_flow:
            return self._flow_setting.get("value")
        value = self.coordinator.data["devices"].get(self.uid, {}).get(
            self.entity_description.key
        )
        if value is not None:
            return float(value)
        if self.entity_description.tag is not None:
            # Home Assistant renders a Number entity with a None state as
            # unavailable and disables the input. Keep Boost editable while the
            # first RF mailbox read is still pending. This value is not persisted
            # as confirmed; any user write is immediately verified by readback.
            return 0.0
        return None

    async def async_set_native_value(self, value: float) -> None:
        """Write a speed setting and confirm it from VMD readback."""
        if not self.available:
            raise HomeAssistantError(translation_domain="alnor_brdg_discovery", translation_key="command_failed")
        if self._is_flow and (type(value) not in (int, float) or not math.isfinite(value)
                             or not self.native_min_value <= value <= self.native_max_value):
            raise HomeAssistantError(translation_domain="alnor_brdg_discovery", translation_key="command_failed")
        step = self.native_step
        normalized = round(self.native_min_value + round((float(value) - self.native_min_value) / step) * step, 3)
        if self._is_flow and not self.native_min_value <= normalized <= self.native_max_value:
            raise HomeAssistantError(translation_domain="alnor_brdg_discovery", translation_key="command_failed")
        if self._confirm_task and not self._confirm_task.done():
            self._confirm_task.cancel()
        previous = self.native_value
        self._optimistic_value = normalized
        self.async_write_ha_state()
        try:
            if self._is_flow:
                await self.coordinator.async_write_flow_setting(self.uid, self.entity_description.key, normalized)
                self._optimistic_value = None
                self.async_write_ha_state()
                return
            if self.entity_description.tag is not None:
                # Generic Boost settings are confirmed immediately by an explicit
                # readback of the same tag. Once the readback matches, publish the
                # confirmed value and do not wait for the normal coordinator poll.
                confirmed = await self.coordinator.async_write_generic_percent_setting(
                    self.uid, self.entity_description.tag, normalized
                )
                self._optimistic_value = None
                self.async_write_ha_state()
                return
            elif self.entity_description.register is not None:
                await self.coordinator.device_api.set_speed_setting(
                    self.uid,
                    self.entity_description.key,
                    int(round(normalized)),
                )
            else:
                raise RuntimeError("Number entity has neither register nor setting tag")
        except HomeAssistantError:
            self._optimistic_value = float(previous) if previous is not None else None
            self.async_write_ha_state()
            raise
        self._confirm_task = self.hass.async_create_task(
            self._async_confirm_value(normalized),
            f"Alnor confirm {self.entity_description.key} UID {self.uid}",
        )

    async def _async_confirm_value(self, expected: float) -> None:
        """Poll readback for up to 15 seconds."""
        try:
            elapsed = 0
            for deadline in (2, 5, 10, 15):
                await asyncio.sleep(deadline - elapsed)
                elapsed = deadline
                await self.coordinator.async_request_refresh()
                actual = self.coordinator.data.get("devices", {}).get(
                    self.uid, {}
                ).get(self.entity_description.key)
                if actual is not None and abs(float(actual) - expected) <= 0.01:
                    self._optimistic_value = None
                    self.async_write_ha_state()
                    return
            self._optimistic_value = None
            self.async_write_ha_state()
        except asyncio.CancelledError:
            raise
        finally:
            self._confirm_task = None

    async def async_will_remove_from_hass(self) -> None:
        """Cancel pending confirmation task."""
        if self._confirm_task and not self._confirm_task.done():
            self._confirm_task.cancel()
        await super().async_will_remove_from_hass()
