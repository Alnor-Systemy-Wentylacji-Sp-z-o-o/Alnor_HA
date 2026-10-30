"""Select platform for Alnor binding and VMD controls."""

from __future__ import annotations

import asyncio
import voluptuous as vol

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers import entity_platform

from .const import BINDING_PRODUCTS, DOMAIN
from .coordinator import AlnorCoordinator
from .entity import AlnorHubEntity, AlnorRfEntity
from .modes import effective_mode, mode_confirmed

PARALLEL_UPDATES = 0

MODE_TO_VALUE = {
    "off": 0,
    "away": 1,
    "low": 2,
    "medium": 3,
    "high": 4,
    "auto": 5,
    "boost": 7,
}
VALUE_TO_MODE = {value: mode for mode, value in MODE_TO_VALUE.items()}

BYPASS_TO_VALUE = {
    "closed": 0,
    "open": 100,
    "auto": 255,
}
VALUE_TO_BYPASS = {value: mode for mode, value in BYPASS_TO_VALUE.items()}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Alnor select entities."""
    coordinator: AlnorCoordinator = entry.runtime_data
    entity_platform.async_get_current_platform().async_register_entity_service(
        "set_timed_speed",
        {vol.Required("mode"): vol.In(["low", "medium", "high"]),
         vol.Required("duration"): vol.All(vol.Coerce(float), vol.In(range(1, 1081)), vol.Coerce(int))},
        "async_set_timed_speed",
    )
    entities: list[SelectEntity] = [
        AlnorBindingModelSelect(coordinator),
        AlnorBindingUidSelect(coordinator),
    ]
    for uid, device in coordinator.data.get("devices", {}).items():
        if not device.get("supported") or device.get("device_type") != "vmd":
            continue
        entities.append(AlnorVmdModeSelect(coordinator, uid))
        entities.append(AlnorVmdBypassSelect(coordinator, uid))
    async_add_entities(entities)


class AlnorBindingModelSelect(AlnorHubEntity, SelectEntity):
    """Select the product model for the next binding operation."""

    _attr_translation_key = "binding_model"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = list(BINDING_PRODUCTS)

    def __init__(self, coordinator: AlnorCoordinator) -> None:
        super().__init__(coordinator, "binding_model")

    @property
    def current_option(self) -> str:
        """Return the selected product model."""
        return self.coordinator.binding_model

    async def async_select_option(self, option: str) -> None:
        """Select the product model."""
        if option not in BINDING_PRODUCTS:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_binding_model",
                translation_placeholders={"model": option},
            )
        await self.coordinator.async_set_binding_model(option)


class AlnorBindingUidSelect(AlnorHubEntity, SelectEntity):
    """Select a free UID for the next binding operation."""

    _attr_translation_key = "binding_uid"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: AlnorCoordinator) -> None:
        super().__init__(coordinator, "binding_uid_select")

    @property
    def options(self) -> list[str]:
        """Return currently free UIDs."""
        return [str(uid) for uid in self.coordinator.available_binding_uids]

    @property
    def current_option(self) -> str | None:
        """Return the selected UID if it is still free."""
        uid = self.coordinator.binding_uid
        return str(uid) if uid in self.coordinator.available_binding_uids else None

    async def async_select_option(self, option: str) -> None:
        """Select a free UID."""
        try:
            uid = int(option)
        except ValueError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="uid_out_of_range",
            ) from err
        await self.coordinator.async_set_binding_uid(uid)


class AlnorVmdModeSelect(AlnorRfEntity, SelectEntity):
    """Requested ventilation mode with optimistic UI and readback confirmation."""

    _attr_translation_key = "requested_mode"
    _attr_options = list(MODE_TO_VALUE)

    async def async_set_timed_speed(self, mode: str, duration: int) -> None:
        """Start timed ventilation through the existing mode control entity."""
        if self._confirm_task and not self._confirm_task.done():
            self._confirm_task.cancel()
        self._optimistic_option = None
        try:
            await self.coordinator.async_set_vmd_mode(self.uid, MODE_TO_VALUE[mode], duration)
        finally:
            self.async_write_ha_state()
        await self.coordinator.async_request_refresh()

    def __init__(self, coordinator: AlnorCoordinator, uid: int) -> None:
        super().__init__(coordinator, uid, "requested_mode")
        self._optimistic_option: str | None = None
        self._confirm_task: asyncio.Task[None] | None = None

    @property
    def current_option(self) -> str | None:
        """Return the requested mode."""
        if self._optimistic_option is not None:
            return self._optimistic_option
        value = effective_mode(self.coordinator.data.get("devices", {}).get(self.uid, {}))
        return VALUE_TO_MODE.get(value)

    async def async_select_option(self, option: str) -> None:
        """Write the requested mode."""
        if option not in MODE_TO_VALUE:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_mode",
                translation_placeholders={"mode": option},
            )
        if self._confirm_task and not self._confirm_task.done():
            self._confirm_task.cancel()
        previous = VALUE_TO_MODE.get(
            self.coordinator.data["devices"].get(self.uid, {}).get(
                "requested_mode"
            )
        )
        self._optimistic_option = option
        self.async_write_ha_state()
        try:
            await self.coordinator.async_set_vmd_mode(
                self.uid, MODE_TO_VALUE[option]
            )
        except HomeAssistantError:
            self._optimistic_option = previous
            self.async_write_ha_state()
            raise
        self._confirm_task = self.hass.async_create_task(
            self._async_confirm_option(option),
            f"Alnor confirm mode UID {self.uid}",
        )

    async def _async_confirm_option(self, option: str) -> None:
        """Poll mode readback for up to 45 seconds."""
        expected = MODE_TO_VALUE[option]
        try:
            elapsed = 0
            for deadline in (2, 5, 10, 15, 25, 35, 45):
                await asyncio.sleep(deadline - elapsed)
                elapsed = deadline
                await self.coordinator.async_request_refresh()
                device = self.coordinator.data.get("devices", {}).get(self.uid, {})
                if mode_confirmed(device, expected):
                    self._optimistic_option = None
                    self.async_write_ha_state()
                    return
            self._optimistic_option = None
            self.async_write_ha_state()
        except asyncio.CancelledError:
            raise
        finally:
            if self._confirm_task is asyncio.current_task():
                self._confirm_task = None

    async def async_will_remove_from_hass(self) -> None:
        """Cancel pending confirmation task."""
        if self._confirm_task and not self._confirm_task.done():
            self._confirm_task.cancel()
        await super().async_will_remove_from_hass()


class AlnorVmdBypassSelect(AlnorRfEntity, SelectEntity):
    """Requested bypass mode with optimistic UI and readback confirmation."""

    _attr_translation_key = "requested_bypass_mode"
    _attr_options = list(BYPASS_TO_VALUE)

    def __init__(self, coordinator: AlnorCoordinator, uid: int) -> None:
        super().__init__(coordinator, uid, "requested_bypass_mode")
        self._optimistic_option: str | None = None
        self._confirm_task: asyncio.Task[None] | None = None

    @property
    def current_option(self) -> str | None:
        """Return the requested bypass mode."""
        if self._optimistic_option is not None:
            return self._optimistic_option
        value = self.coordinator.data["devices"].get(self.uid, {}).get(
            "requested_bypass_mode"
        )
        return VALUE_TO_BYPASS.get(value)

    @property
    def available(self) -> bool:
        """Return availability only when bypass control is supported."""
        device = self.coordinator.data.get("devices", {}).get(self.uid, {})
        return super().available and (
            self._optimistic_option is not None
            or device.get("requested_bypass_mode") is not None
        )

    async def async_select_option(self, option: str) -> None:
        """Write the requested bypass mode."""
        if option not in BYPASS_TO_VALUE:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_bypass_mode",
                translation_placeholders={"mode": option},
            )
        if self._confirm_task and not self._confirm_task.done():
            self._confirm_task.cancel()
        previous = VALUE_TO_BYPASS.get(
            self.coordinator.data["devices"].get(self.uid, {}).get(
                "requested_bypass_mode"
            )
        )
        self._optimistic_option = option
        self.async_write_ha_state()
        try:
            await self.coordinator.async_write_register(
                self.uid, 41550, BYPASS_TO_VALUE[option]
            )
        except HomeAssistantError:
            self._optimistic_option = previous
            self.async_write_ha_state()
            raise
        self._confirm_task = self.hass.async_create_task(
            self._async_confirm_option(option),
            f"Alnor confirm bypass UID {self.uid}",
        )

    async def _async_confirm_option(self, option: str) -> None:
        """Poll readback for up to 15 seconds."""
        expected = BYPASS_TO_VALUE[option]
        try:
            elapsed = 0
            for deadline in (2, 5, 10, 15):
                await asyncio.sleep(deadline - elapsed)
                elapsed = deadline
                await self.coordinator.async_request_refresh()
                actual = self.coordinator.data.get("devices", {}).get(
                    self.uid, {}
                ).get("requested_bypass_mode")
                if actual == expected:
                    self._optimistic_option = None
                    self.async_write_ha_state()
                    return
            self._optimistic_option = None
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
