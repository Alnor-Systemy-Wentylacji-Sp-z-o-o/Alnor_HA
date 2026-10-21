"""Button platform for Alnor gateway and RF-device actions."""

from __future__ import annotations

import asyncio

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import AlnorCoordinator
from .entity import AlnorHubEntity, AlnorRfEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Alnor button entities."""
    coordinator: AlnorCoordinator = entry.runtime_data
    entities: list[ButtonEntity] = [
        AlnorStartBindingButton(coordinator),
        AlnorAbortBindingButton(coordinator),
        AlnorRescanButton(coordinator),
    ]
    entities.extend(
        AlnorResetFilterButton(coordinator, uid)
        for uid, device in coordinator.data.get("devices", {}).items()
        if device.get("supported") and device.get("device_type") == "vmd"
    )

    # TEST BUILD ONLY: expose two deliberately explicit candidate unbind
    # commands on every supported RF device. They are separate buttons so a
    # test can be performed on one chosen UID without touching other devices.
    for uid, device in coordinator.data.get("devices", {}).items():
        if not device.get("supported"):
            continue
        entities.append(AlnorTestUnbindButton(coordinator, uid, 2))
        entities.append(AlnorTestUnbindButton(coordinator, uid, 4))

    async_add_entities(entities)


class AlnorStartBindingButton(AlnorHubEntity, ButtonEntity):
    """Start RF-device binding."""

    _attr_translation_key = "start_binding"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: AlnorCoordinator) -> None:
        super().__init__(coordinator, "start_binding")

    async def async_press(self) -> None:
        """Start the binding operation."""
        await self.coordinator.async_start_binding()


class AlnorAbortBindingButton(AlnorHubEntity, ButtonEntity):
    """Abort RF-device binding."""

    _attr_translation_key = "abort_binding"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: AlnorCoordinator) -> None:
        super().__init__(coordinator, "abort_binding")

    async def async_press(self) -> None:
        """Abort the binding operation."""
        await self.coordinator.async_abort_binding()


class AlnorRescanButton(AlnorHubEntity, ButtonEntity):
    """Refresh the list of devices connected to the gateway."""

    _attr_translation_key = "rescan_devices"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: AlnorCoordinator) -> None:
        super().__init__(coordinator, "rescan_devices")

    async def async_press(self) -> None:
        """Refresh paired devices."""
        await self.coordinator.async_rescan_devices()


class AlnorResetFilterButton(AlnorRfEntity, ButtonEntity):
    """Reset the filter counter with optimistic state and readback confirmation."""

    _attr_translation_key = "reset_filter"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: AlnorCoordinator, uid: int) -> None:
        super().__init__(coordinator, uid, "reset_filter")
        self._confirm_task: asyncio.Task[None] | None = None

    async def async_press(self) -> None:
        """Reset the filter counter."""
        if self._confirm_task and not self._confirm_task.done():
            self._confirm_task.cancel()

        device = self.coordinator.data.get("devices", {}).get(self.uid, {})
        expected_days = device.get("filter_period")
        if expected_days is None:
            expected_days = device.get("filter_days")
        expected_percent = 100

        optimistic = self.coordinator.filter_reset_optimistic
        optimistic[self.uid] = {
            "filter_days": expected_days,
            "filter_percent": expected_percent,
        }
        self.coordinator.async_update_listeners()

        try:
            await self.coordinator.async_write_register(self.uid, 42000, 0)
        except HomeAssistantError:
            optimistic.pop(self.uid, None)
            self.coordinator.async_update_listeners()
            raise

        self._confirm_task = self.hass.async_create_task(
            self._async_confirm_reset(expected_days, expected_percent),
            f"Alnor confirm filter reset UID {self.uid}",
        )

    async def _async_confirm_reset(
        self, expected_days: int | None, expected_percent: int
    ) -> None:
        """Keep the optimistic value briefly, then use device readback."""
        optimistic = self.coordinator.filter_reset_optimistic
        try:
            elapsed = 0
            for deadline in (2, 5, 10, 15):
                await asyncio.sleep(deadline - elapsed)
                elapsed = deadline
                await self.coordinator.async_request_refresh()
                device = self.coordinator.data.get("devices", {}).get(self.uid, {})
                actual_days = device.get("filter_days")
                actual_percent = device.get("filter_percent")
                if (
                    expected_days is not None
                    and actual_days == expected_days
                    or actual_percent == expected_percent
                ):
                    optimistic.pop(self.uid, None)
                    self.coordinator.async_update_listeners()
                    return

            optimistic.pop(self.uid, None)
            self.coordinator.async_update_listeners()
        except asyncio.CancelledError:
            raise
        finally:
            self._confirm_task = None

    async def async_will_remove_from_hass(self) -> None:
        """Cancel pending confirmation when the entity is removed."""
        if self._confirm_task and not self._confirm_task.done():
            self._confirm_task.cancel()
        await super().async_will_remove_from_hass()


class AlnorTestUnbindButton(AlnorRfEntity, ButtonEntity):
    """TEST BUILD: try one candidate BRDG unbind command."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self, coordinator: AlnorCoordinator, uid: int, command_type: int
    ) -> None:
        if command_type not in (2, 4):
            raise ValueError("Unsupported unbind test command")
        self._command_type = command_type
        method = "a" if command_type == 2 else "b"
        self._attr_translation_key = f"test_unbind_method_{method}"
        super().__init__(coordinator, uid, f"test_unbind_method_{method}")

    async def async_press(self) -> None:
        """Run one controlled candidate unbind test for this RF UID."""
        await self.coordinator.async_test_unbind(self.uid, self._command_type)
