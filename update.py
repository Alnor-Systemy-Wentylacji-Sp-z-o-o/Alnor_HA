"""Firmware update status and Ethernet installation for the BRDG gateway."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from homeassistant.components.update import UpdateDeviceClass, UpdateEntity, UpdateEntityFeature
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity import EntityCategory
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .coordinator import AlnorCoordinator
from .entity import AlnorHubEntity
from .firmware_manifest import BUILTIN_BRDG_RELEASE, BUILTIN_BRDG_DOWNLOAD_URL
from .firmware_update import async_install_firmware
from .modbus_client import AlnorModbusError
from .pyalnor.decoding import decode_firmware_version
from .pyalnor.exceptions import FirmwareUpdateTimeout

PARALLEL_UPDATES = 0
_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the BRDG firmware status entity."""
    coordinator: AlnorCoordinator = entry.runtime_data
    async_add_entities([AlnorBrdgFirmwareUpdate(coordinator)])


class AlnorBrdgFirmwareUpdate(AlnorHubEntity, UpdateEntity):
    """Install the known firmware release on an older BRDG."""

    _attr_translation_key = "gateway_firmware"
    _attr_device_class = UpdateDeviceClass.FIRMWARE
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: AlnorCoordinator) -> None:
        super().__init__(coordinator, "gateway_firmware")
        self._installing = False
        self._update_status = None
        self.coordinator.firmware_update_diagnostics = []
        self.coordinator.firmware_update_error = None

    @property
    def supported_features(self) -> UpdateEntityFeature:
        features = UpdateEntityFeature.PROGRESS
        try:
            eligible = (
                int(self.installed_version) < BUILTIN_BRDG_RELEASE.latest_version
                and self.latest_version == str(BUILTIN_BRDG_RELEASE.latest_version)
                and self.release_url == BUILTIN_BRDG_RELEASE.release_url
            )
        except (TypeError, ValueError):
            eligible = False
        if eligible or self._installing:
            features |= UpdateEntityFeature.INSTALL
        return features

    @property
    def available(self) -> bool:
        return self._installing or super().available

    async def async_install(self, version: str | None, backup: bool, **kwargs) -> None:
        """Install only the approved release, without downgrade or double start."""
        if self._installing:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="update_already_in_progress")
        if backup or version not in (None, str(BUILTIN_BRDG_RELEASE.latest_version)):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unsupported_update_request")
        if not self.supported_features & UpdateEntityFeature.INSTALL:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="update_not_available")
        self._installing = self._attr_in_progress = True
        self.coordinator.firmware_update_diagnostics = []
        self.coordinator.firmware_update_error = None

        def report(status, percentage):
            self._update_status = status
            self._attr_update_percentage = percentage
            history = self.coordinator.firmware_update_diagnostics
            if not history or history[-1]["status"] != status:
                history.append({"time": datetime.now(timezone.utc).isoformat(), "status": status})
                del history[:-50]
                _LOGGER.info("BRDG firmware update: %s", status)
            self.async_write_ha_state()

        report("Przygotowanie aktualizacji", None)
        try:
            raw = await async_install_firmware(
                lambda: self.coordinator.client,
                BUILTIN_BRDG_DOWNLOAD_URL,
                BUILTIN_BRDG_RELEASE.latest_version,
                report,
            )
            hub = self.coordinator.data["hub"]
            hub.update(decode_firmware_version(raw))
            self.coordinator.async_set_updated_data(self.coordinator.data)
        except (ValueError, AlnorModbusError) as err:
            message = f"{self._update_status}: {err}"
            report(message, None)
            _LOGGER.error("BRDG firmware update failed: %s", message)
            self.coordinator.firmware_update_error = {
                "exception_type": type(err).__name__,
                **{key: getattr(err, key, None) for key in (
                    "exception_code", "unit_id", "function", "address", "count",
                    "target_version", "last_download_status")},
            }
            key = "firmware_update_timeout" if isinstance(err, FirmwareUpdateTimeout) else "firmware_update_failed"
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key=key) from err
        finally:
            self._installing = self._attr_in_progress = False
            self.async_write_ha_state()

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
            "firmware_update_status": self._update_status,
        }

    def version_is_newer(self, latest_version: str, installed_version: str) -> bool:
        """Compare the numeric one-byte firmware versions used by the BRDG."""
        try:
            return int(latest_version) > int(installed_version)
        except (TypeError, ValueError):
            return super().version_is_newer(latest_version, installed_version)
