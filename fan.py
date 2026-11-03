"""Native fan platform for Alnor VMD ventilation units."""
from __future__ import annotations

import asyncio
import time
import voluptuous as vol
from typing import Any

from homeassistant.components.fan import FanEntity, FanEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers import entity_platform
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from .coordinator import AlnorCoordinator
from .entity import AlnorVmdEntity
from .const import DOMAIN
from .modes import effective_mode, mode_confirmed

from .pyalnor.modes import (MODE_AUTO, MODE_AWAY, MODE_BOOST, MODE_HIGH, MODE_LOW, MODE_MEDIUM, MODE_OFF)

PARALLEL_UPDATES = 0


MODE_TO_PERCENTAGE = {
    MODE_OFF: 0,
    MODE_LOW: 33,
    MODE_MEDIUM: 67,
    MODE_HIGH: 100,
}
MANUAL_PRESET = "manual"
PRESET_TO_MODE = {
    "away": MODE_AWAY,
    "auto": MODE_AUTO,
    "boost": MODE_BOOST,
}
MODE_TO_PRESET = {value: key for key, value in PRESET_TO_MODE.items()}
MANUAL_MODES = {MODE_OFF, MODE_LOW, MODE_MEDIUM, MODE_HIGH}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up one native fan entity for every connected VMD."""
    coordinator: AlnorCoordinator = entry.runtime_data
    entity_platform.async_get_current_platform().async_register_entity_service(
        "set_operating_mode",
        {vol.Required("mode"): vol.In(["off", "away", "low", "medium", "high", "auto", "boost"])},
        "async_set_operating_mode",
    )
    # Keep compatibility with HA versions supported by this custom integration.
    entity_platform.async_get_current_platform().async_register_entity_service(
        "set_timed_mode",
        {vol.Required("mode"): vol.In(["low", "medium", "high"]),
         vol.Required("duration"): vol.All(vol.Coerce(float), vol.In(range(1, 1081)), vol.Coerce(int))},
        "async_set_timed_mode",
    )
    async_add_entities(
        AlnorVmdFan(coordinator, uid)
        for uid, device in coordinator.data.get("devices", {}).items()
        if device.get("supported") and device.get("device_type") == "vmd"
    )


class AlnorVmdFan(AlnorVmdEntity, FanEntity):
    """Represent a VMD ventilation unit using Home Assistant's fan model."""

    _attr_translation_key = "ventilation"
    _attr_speed_count = 3
    _attr_preset_modes = [MANUAL_PRESET, *PRESET_TO_MODE]

    @property
    def supported_features(self) -> FanEntityFeature:
        """Expose speed controls only while the VMD is in manual mode.

        Home Assistant's native fan dialog otherwise makes a live fan
        percentage look like a selected manual speed while Away/Auto/Boost is
        active. Hiding SET_SPEED for special presets keeps the two concepts
        visually separate. Selecting the Manual preset enables speed control
        again.
        """
        features = (
            FanEntityFeature.PRESET_MODE
            | FanEntityFeature.TURN_ON
            | FanEntityFeature.TURN_OFF
        )
        if self._mode not in MODE_TO_PRESET:
            features |= FanEntityFeature.SET_SPEED
        return features

    def __init__(self, coordinator: AlnorCoordinator, uid: int) -> None:
        super().__init__(coordinator, uid, "fan")
        self._optimistic_mode: int | None = None
        self._confirm_task: asyncio.Task[None] | None = None
        self._last_manual_mode: int = MODE_LOW
        self._last_read_mode: int | None = None
        self._transition_until = 0.0
        self._mode_lock = asyncio.Lock()

    @property
    def available(self) -> bool:
        """Allow a brief readback gap while changing mode, not an indefinite outage."""
        return bool(super().available or (
            time.monotonic() < self._transition_until
            and self._optimistic_mode is not None
            and self.uid in self.coordinator.data.get("hub", {}).get("uids", [])
        ))

    @property
    def _mode(self) -> int | None:
        if self._optimistic_mode is not None:
            return self._optimistic_mode
        value = effective_mode(self.coordinator.data.get("devices", {}).get(self.uid, {}))
        if value is not None:
            self._last_read_mode = int(value)
            return self._last_read_mode
        return self._last_read_mode if time.monotonic() < self._transition_until else None

    @property
    def is_on(self) -> bool | None:
        """Return whether ventilation is enabled."""
        mode = self._mode
        return None if mode is None else mode != MODE_OFF

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose timed operation without introducing selectable fake presets."""
        device = self.coordinator.data.get("devices", {}).get(self.uid, {})
        actual = device.get("actual_mode")
        timed = actual in (11, 12, 13)
        return {
            "alnor_mode_controls": 1,
            "actual_mode": actual,
            "timed_mode": timed,
            "remaining_time_minutes": device.get("timer_remaining") if timed else None,
        }

    @property
    def percentage(self) -> int | None:
        """Return only the selected manual speed.

        Away/Auto/Boost can still have a live fan percentage, but exposing that
        value through FanEntity.percentage makes Home Assistant highlight one
        of the manual speed buttons. While a special preset is active we
        therefore return None and expose the live percentages through the
        dedicated supply/exhaust sensor entities instead.
        """
        mode = self._mode
        if mode in MODE_TO_PERCENTAGE:
            return MODE_TO_PERCENTAGE[mode]
        return None

    @property
    def preset_mode(self) -> str | None:
        """Return Manual or the active special operating mode."""
        mode = self._mode
        if mode in MANUAL_MODES:
            return MANUAL_PRESET
        return MODE_TO_PRESET.get(mode)

    async def async_turn_on(
        self,
        percentage: int | None = None,
        preset_mode: str | None = None,
        **kwargs: Any,
    ) -> None:
        """Turn on ventilation using a requested speed or preset."""
        if preset_mode is not None:
            await self.async_set_preset_mode(preset_mode)
            return
        if percentage is not None:
            await self.async_set_percentage(percentage)
            return
        current = self._mode
        await self._async_set_mode(current if current not in (None, MODE_OFF) else MODE_AUTO)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off ventilation."""
        await self._async_set_mode(MODE_OFF)

    async def async_set_percentage(self, percentage: int) -> None:
        """Map HA percentage to the three VMD manual speed levels."""
        if percentage <= 0:
            mode = MODE_OFF
        elif percentage <= 33:
            mode = MODE_LOW
        elif percentage <= 67:
            mode = MODE_MEDIUM
        else:
            mode = MODE_HIGH
        await self._async_set_mode(mode)

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set Manual, Away, Auto or Boost mode."""
        if preset_mode == MANUAL_PRESET:
            await self._async_set_mode(self._last_manual_mode)
            return
        if preset_mode not in PRESET_TO_MODE:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_preset_mode",
                translation_placeholders={"preset_mode": preset_mode},
            )
        await self._async_set_mode(PRESET_TO_MODE[preset_mode])

    async def async_set_operating_mode(self, mode: str) -> None:
        """Select a real VMD mode from the seven-button more-info control."""
        modes = {"off": MODE_OFF, "away": MODE_AWAY, "low": MODE_LOW,
                 "medium": MODE_MEDIUM, "high": MODE_HIGH, "auto": MODE_AUTO,
                 "boost": MODE_BOOST}
        if mode not in modes:
            raise ServiceValidationError("Invalid VMD operating mode")
        await self._async_set_mode(modes[mode])

    async def async_set_timed_mode(self, mode: str, duration: int) -> None:
        """Start a timed override; actual mode/remaining time come from VMD."""
        async with self._mode_lock:
            if self._confirm_task and not self._confirm_task.done():
                self._confirm_task.cancel()
            self._optimistic_mode = None
            self._transition_until = 0.0
            try:
                await self.coordinator.async_set_vmd_mode(
                    self.uid, {"low": 2, "medium": 3, "high": 4}[mode], duration
                )
            finally:
                self.async_write_ha_state()
            await self.coordinator.async_request_refresh()

    async def _async_set_mode(self, mode: int) -> None:
        async with self._mode_lock:
            await self._async_write_mode(mode)

    async def _async_write_mode(self, mode: int) -> None:
        """Write mode with optimistic state and readback confirmation."""
        if self._confirm_task and not self._confirm_task.done():
            self._confirm_task.cancel()

        previous = self._mode
        self._transition_until = time.monotonic() + 50
        if mode in MANUAL_MODES and mode != MODE_OFF:
            self._last_manual_mode = mode
        self._optimistic_mode = mode
        self.async_write_ha_state()
        try:
            await self.coordinator.async_set_vmd_mode(self.uid, mode)
        except HomeAssistantError:
            self._optimistic_mode = previous
            self._transition_until = 0
            self.async_write_ha_state()
            raise

        self._confirm_task = self.hass.async_create_task(
            self._async_confirm_mode(mode),
            f"Alnor confirm fan mode UID {self.uid}",
        )

    async def _async_confirm_mode(self, expected: int) -> None:
        """Poll readback for up to 45 seconds."""
        try:
            elapsed = 0
            for deadline in (2, 5, 10, 15, 25, 35, 45):
                await asyncio.sleep(deadline - elapsed)
                elapsed = deadline
                await self.coordinator.async_request_refresh()
                device = self.coordinator.data.get("devices", {}).get(self.uid, {})
                if mode_confirmed(device, expected):
                    self._last_read_mode = expected
                    self._transition_until = 0
                    self._optimistic_mode = None
                    self.async_write_ha_state()
                    return
            self._optimistic_mode = None
            self._transition_until = 0
            self.async_write_ha_state()
        except asyncio.CancelledError:
            raise
        finally:
            if self._confirm_task is asyncio.current_task():
                self._confirm_task = None

    async def async_will_remove_from_hass(self) -> None:
        """Cancel pending readback task when entity is unloaded."""
        if self._confirm_task and not self._confirm_task.done():
            self._confirm_task.cancel()
        await super().async_will_remove_from_hass()
