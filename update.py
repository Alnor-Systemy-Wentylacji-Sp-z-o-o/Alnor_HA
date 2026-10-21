"""Read-only firmware update status for the Alnor BRDG gateway."""

from __future__ import annotations

from homeassistant.components.update import UpdateDeviceClass, UpdateEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import AlnorCoordinator
from .entity import AlnorHubEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the BRDG firmware status entity."""
    coordinator: AlnorCoordinator = entry.runtime_data
    async_add_entities([AlnorBrdgFirmwareUpdate(coordinator)])


class AlnorBrdgFirmwareUpdate(AlnorHubEntity, UpdateEntity):
    """Show installed and expected BRDG firmware without installing it."""

    _attr_translation_key = "gateway_firmware"
    _attr_device_class = UpdateDeviceClass.FIRMWARE

    def __init__(self, coordinator: AlnorCoordinator) -> None:
        super().__init__(coordinator, "gateway_firmware")

    @property
    def installed_version(self) -> str | None:
        """Return the firmware version read from BRDG register 40004."""
        version = self.coordinator.data.get("hub", {}).get("firmware_version")
        return str(version) if version is not None else None

    @property
    def latest_version(self) -> str | None:
        """Return the latest released version from the remote manifest."""
        version = self.coordinator.data.get("hub", {}).get(
            "latest_firmware_version"
        )
        return str(version) if version is not None else None

    @property
    def release_url(self) -> str | None:
        """Return the release information URL published in the manifest."""
        value = self.coordinator.data.get("hub", {}).get("firmware_release_url")
        return str(value) if value else None

    @property
    def release_summary(self) -> str | None:
        """Return release notes published in the manifest."""
        value = self.coordinator.data.get("hub", {}).get("firmware_release_summary")
        return str(value) if value else None

    @property
    def extra_state_attributes(self) -> dict[str, str | None]:
        """Expose non-sensitive manifest diagnostics."""
        hub = self.coordinator.data.get("hub", {})
        return {
            "manifest_url": hub.get("firmware_manifest_url"),
            "last_checked": hub.get("firmware_manifest_last_checked"),
            "manifest_error": hub.get("firmware_manifest_error"),
            "published_at": hub.get("firmware_release_published_at"),
        }

    def version_is_newer(self, latest_version: str, installed_version: str) -> bool:
        """Compare the numeric one-byte firmware versions used by the BRDG."""
        try:
            return int(latest_version) > int(installed_version)
        except (TypeError, ValueError):
            return super().version_is_newer(latest_version, installed_version)
