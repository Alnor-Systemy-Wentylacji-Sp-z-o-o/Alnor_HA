"""Common entities for the Alnor integration."""

from __future__ import annotations

from urllib.parse import quote

from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import AlnorCoordinator
from .registry import get_entry_device


class AlnorHubEntity(CoordinatorEntity[AlnorCoordinator]):
    """Base entity attached to the BRDG hub."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: AlnorCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._key = key
        identity = coordinator.gateway_identity
        self._attr_unique_id = f"{identity}_hub_{key}"

    @property
    def device_info(self) -> DeviceInfo:
        """Return current BRDG metadata, including its firmware version."""
        identity = self.coordinator.gateway_identity
        firmware_version = self.coordinator.data.get("hub", {}).get(
            "firmware_version"
        )
        return DeviceInfo(
            identifiers={(DOMAIN, f"brdg_{identity}")},
            connections={(CONNECTION_NETWORK_MAC, self.coordinator.mac)},
            name=f"Alnor BRDG ({self.coordinator.host})",
            manufacturer="Alnor",
            model="BRDG-02EM23",
            configuration_url=f"homeassistant://alnor-binding?gateway={quote(identity, safe='')}",
            sw_version=(
                str(firmware_version) if firmware_version is not None else None
            ),
        )


class AlnorRfEntity(CoordinatorEntity[AlnorCoordinator]):
    """Base entity attached to an RF device behind the BRDG."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: AlnorCoordinator, uid: int, key: str) -> None:
        super().__init__(coordinator)
        self.uid = uid
        self._key = key
        device = coordinator.data.get("devices", {}).get(uid, {})
        rf_unique_id = device.get("rf_unique_id") or f"uid_{uid}"
        self._attr_unique_id = f"rf_{rf_unique_id}_{key}"

    @property
    def device_info(self) -> DeviceInfo:
        """Return stable device metadata independent of the current UID."""
        device = self.coordinator.data["devices"].get(self.uid, {})
        rf_unique_id = device.get("rf_unique_id") or f"uid_{self.uid}"
        model = device.get("model", "Alnor RF")
        stable_suffix = str(rf_unique_id)[-4:].upper()
        hub_identifier = (DOMAIN, f"brdg_{self.coordinator.gateway_identity}")
        if "via_device_id" in DeviceInfo.__annotations__:
            hub = get_entry_device(dr.async_get(self.coordinator.hass),
                                   self.coordinator.entry.entry_id, hub_identifier)
            via = {"via_device_id": hub.id} if hub else {}
        else:
            via = {"via_device": hub_identifier}
        return DeviceInfo(
            identifiers={(DOMAIN, f"rf_{rf_unique_id}")},
            name=f"{model} · UID {self.uid} · {stable_suffix}",
            manufacturer="Alnor",
            model=model,
            model_id=f"0x{device.get('product_id', 0):08X}",
            serial_number=str(rf_unique_id).upper(),
            sw_version=(
                str(device["firmware_version"])
                if device.get("firmware_version") is not None
                else None
            ),
            **via,
        )

    @property
    def available(self) -> bool:
        """Return whether the RF device is present and supported."""
        device = self.coordinator.data.get("devices", {}).get(self.uid)
        return bool(super().available and device and device.get("supported"))


# Backwards-compatible class name used by platform modules in earlier builds.
AlnorVmdEntity = AlnorRfEntity
