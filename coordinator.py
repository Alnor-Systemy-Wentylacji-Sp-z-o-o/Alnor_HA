"""Coordinator for Alnor BRDG and connected RF devices."""
from __future__ import annotations

import asyncio
import logging
import math
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr, issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    BINDING_PRODUCTS,
    BOOST_EXHAUST_TAG,
    BOOST_SUPPLY_TAG,
    BRDG_PRODUCT_ID,
    CONF_BINDING_MODEL,
    CONF_BINDING_UID,
    CONF_BOOST_SETTING_CACHE,
    CONF_FIRMWARE_MANIFEST_CACHE,
    CONF_FIRMWARE_MANIFEST_URL,
    CONF_LATEST_BRDG_FIRMWARE_VERSION,
    CONF_IGNORED_RF_DEVICES,
    VMI_CO2_SENSOR_PRODUCTS,
    VMS_CO2_SENSOR_PRODUCTS,
    HUMIDITY_SENSOR_PRODUCTS,
    DEFAULT_BINDING_MODEL,
    DEFAULT_BINDING_UID,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_RECOVERY_COOLDOWN_SECONDS,
    DEFAULT_RECOVERY_FAILURE_THRESHOLD,
    DOMAIN,
    INVALID_RF_ADDRESSES,
    CONF_MAC,
    CONF_RF_UID_MAP,
    CONF_SCAN_INTERVAL,
    CONF_RECOVERY_FAILURE_THRESHOLD,
    CONF_RECOVERY_COOLDOWN_SECONDS,
    ISSUE_GATEWAY_UNREACHABLE_PREFIX,
    ISSUE_INVALID_RF_PREFIX,
    FIRMWARE_MANIFEST_REFRESH_SECONDS,
    FIRMWARE_MANIFEST_RETRY_SECONDS,
    VMD_SETTINGS_REFRESH_SECONDS,
    VMD_SETTINGS_RETRY_SECONDS,
    SUPPORTED_PRODUCTS,
    VMD_PRODUCTS,
)
from .firmware_manifest import (
    BUILTIN_BRDG_RELEASE,
    FirmwareManifestError,
    FirmwareRelease,
    async_fetch_firmware_manifest,
    validate_manifest_url,
)
from .identity import deduplicate_rf_devices
from .modbus_client import (
    AlnorModbusClient,
    AlnorModbusError,
    AlnorSettingVerificationError,
)
from .pyalnor.devices import AlnorDeviceApi, FLOW_SETTING_TAGS, FLOW_STEERING_METHODS, ABSOLUTE_MAXIMUM_FLOW_TAG
from .scanner import find_brdg_by_mac, normalize_mac
from .registry import get_entry_device

_LOGGER = logging.getLogger(__name__)


class AlnorCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Poll the BRDG and supported connected devices."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        self.host = str(entry.data[CONF_HOST])
        self.port = int(entry.data.get(CONF_PORT, DEFAULT_PORT))
        normalized_mac = normalize_mac(entry.data.get(CONF_MAC))
        if normalized_mac is None:
            raise ValueError("Alnor BRDG config entry has no valid MAC identity")
        self.mac = normalized_mac
        self.gateway_identity = self.mac.replace(":", "")
        self.client = AlnorModbusClient(self.host, self.port)
        self.binding_model = entry.options.get(CONF_BINDING_MODEL, DEFAULT_BINDING_MODEL)
        if self.binding_model not in BINDING_PRODUCTS:
            self.binding_model = DEFAULT_BINDING_MODEL
        self.binding_uid = int(entry.options.get(CONF_BINDING_UID, DEFAULT_BINDING_UID))
        self.scan_interval = int(entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
        self.firmware_manifest_url = validate_manifest_url(
            entry.options.get(CONF_FIRMWARE_MANIFEST_URL, "")
        )
        self._legacy_latest_brdg_firmware_version = int(
            entry.options.get(CONF_LATEST_BRDG_FIRMWARE_VERSION, 0)
        )
        cached_manifest = entry.data.get(CONF_FIRMWARE_MANIFEST_CACHE, {})
        self._firmware_release: FirmwareRelease | None = None
        if (
            isinstance(cached_manifest, dict)
            and cached_manifest.get("source_url") == self.firmware_manifest_url
        ):
            try:
                cached_version = int(cached_manifest["latest_version"])
                if 0 <= cached_version <= 255:
                    self._firmware_release = FirmwareRelease(
                        latest_version=cached_version,
                        release_url=cached_manifest.get("release_url"),
                        release_summary=cached_manifest.get("release_summary"),
                        published_at=cached_manifest.get("published_at"),
                    )
            except (KeyError, TypeError, ValueError):
                self._firmware_release = None
        self._firmware_manifest_last_attempt: float | None = None
        self._firmware_manifest_last_checked: str | None = None
        self._firmware_manifest_last_error: str | None = None
        self.recovery_failure_threshold = int(
            entry.options.get(
                CONF_RECOVERY_FAILURE_THRESHOLD,
                DEFAULT_RECOVERY_FAILURE_THRESHOLD,
            )
        )
        self.recovery_cooldown_seconds = int(
            entry.options.get(
                CONF_RECOVERY_COOLDOWN_SECONDS,
                DEFAULT_RECOVERY_COOLDOWN_SECONDS,
            )
        )
        self._binding_task: asyncio.Task[None] | None = None
        self._vmd_setting_cache: dict[str, dict[str, Any]] = {}
        self._vmd_setting_tasks: dict[str, asyncio.Task] = {}
        self._vmd_setting_tokens: dict[str, object] = {}
        self._vmd_setting_uids: dict[str, int] = {}
        self._vmd_settings_next_read: dict[str, float] = {}
        self._vmd_settings_locks: dict[str, asyncio.Lock] = {}
        self._consecutive_update_failures = 0
        self._last_recovery_attempt: float | None = None
        self._recovery_generation = 0
        self._recovery_lock = asyncio.Lock()
        self.filter_reset_optimistic: dict[int, dict[str, int | None]] = {}
        self.device_api = AlnorDeviceApi(
            lambda: self.client, write_register=self.async_write_register,
            write_registers=self.async_write_registers,
        )
        # Boost tags 149/150 are generic RF settings, not normal cached
        # registers. Keep the last confirmed values by RF identity so a temporary
        # mailbox read failure (or a UID change) does not disable the controls.
        # Each tag is still read once on the first connection in every HA run.
        self._boost_setting_cache: dict[str, dict[str, float]] = {}
        raw_boost_cache = entry.data.get(CONF_BOOST_SETTING_CACHE, {})
        if isinstance(raw_boost_cache, dict):
            for rf_id, raw_values in raw_boost_cache.items():
                if not isinstance(raw_values, dict):
                    continue
                values: dict[str, float] = {}
                for key in ("boost_supply", "boost_exhaust"):
                    try:
                        value = float(raw_values[key])
                    except (KeyError, TypeError, ValueError):
                        continue
                    if 0.0 <= value <= 100.0:
                        values[key] = round(value, 1)
                if values:
                    self._boost_setting_cache[str(rf_id)] = values
        self._boost_initial_read_success: set[tuple[str, str]] = set()
        self._invalid_rf_issue_uids: set[int] = set()
        super().__init__(
            hass,
            logger=_LOGGER,
            name=f"Alnor BRDG {self.gateway_identity}",
            config_entry=entry,
            update_interval=timedelta(seconds=self.scan_interval),
        )

    def async_apply_entry_options(self) -> None:
        """Apply updated config entry options without reloading the integration."""
        self.binding_model = self.entry.options.get(
            CONF_BINDING_MODEL, DEFAULT_BINDING_MODEL
        )
        if self.binding_model not in BINDING_PRODUCTS:
            self.binding_model = DEFAULT_BINDING_MODEL
        self.binding_uid = int(
            self.entry.options.get(CONF_BINDING_UID, DEFAULT_BINDING_UID)
        )
        self.scan_interval = int(
            self.entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        )
        old_manifest_url = self.firmware_manifest_url
        self.firmware_manifest_url = validate_manifest_url(
            self.entry.options.get(CONF_FIRMWARE_MANIFEST_URL, "")
        )
        self._legacy_latest_brdg_firmware_version = int(
            self.entry.options.get(CONF_LATEST_BRDG_FIRMWARE_VERSION, 0)
        )
        if self.firmware_manifest_url != old_manifest_url:
            self._firmware_release = None
            self._firmware_manifest_last_attempt = None
            self._firmware_manifest_last_checked = None
            self._firmware_manifest_last_error = None
        self.recovery_failure_threshold = int(
            self.entry.options.get(
                CONF_RECOVERY_FAILURE_THRESHOLD,
                DEFAULT_RECOVERY_FAILURE_THRESHOLD,
            )
        )
        self.recovery_cooldown_seconds = int(
            self.entry.options.get(
                CONF_RECOVERY_COOLDOWN_SECONDS,
                DEFAULT_RECOVERY_COOLDOWN_SECONDS,
            )
        )
        self.update_interval = timedelta(seconds=self.scan_interval)
        if self.data and (hub := self.data.get("hub")) is not None:
            installed = hub.get("firmware_version")
            latest = self._effective_latest_firmware_version
            hub["latest_firmware_version"] = latest
            hub["firmware_is_current"] = (
                int(installed) >= latest
                if installed is not None and latest is not None
                else None
            )
            self._apply_firmware_manifest_metadata(hub)
        self.async_update_listeners()

    @property
    def _effective_firmware_release(self) -> FirmwareRelease | None:
        """Use the supplied production release when no custom source is set."""
        if self._firmware_release is not None:
            return self._firmware_release
        if not self.firmware_manifest_url and self._legacy_latest_brdg_firmware_version <= 53:
            return BUILTIN_BRDG_RELEASE
        return None

    @property
    def _effective_latest_firmware_version(self) -> int | None:
        """Return remote release version, with legacy manual value as fallback."""
        if self._effective_firmware_release is not None:
            return self._effective_firmware_release.latest_version
        if self._legacy_latest_brdg_firmware_version > 0:
            return self._legacy_latest_brdg_firmware_version
        return None

    def _apply_firmware_manifest_metadata(self, hub: dict[str, Any]) -> None:
        """Expose cached firmware source metadata without performing I/O."""
        release = self._effective_firmware_release
        hub["firmware_manifest_url"] = self.firmware_manifest_url or None
        hub["firmware_manifest_last_checked"] = self._firmware_manifest_last_checked
        hub["firmware_manifest_error"] = self._firmware_manifest_last_error
        hub["firmware_release_url"] = release.release_url if release else None
        hub["firmware_release_summary"] = release.release_summary if release else None
        hub["firmware_release_published_at"] = release.published_at if release else None

    async def _async_refresh_firmware_manifest_if_due(self) -> None:
        """Refresh the public release manifest at a safe, low frequency."""
        if not self.firmware_manifest_url:
            return
        now = time.monotonic()
        retry_after = (
            FIRMWARE_MANIFEST_RETRY_SECONDS
            if self._firmware_manifest_last_error
            else FIRMWARE_MANIFEST_REFRESH_SECONDS
        )
        # A monotonic timestamp of zero is a valid attempt at early system
        # uptime. None means no attempt yet, so startup/options changes read
        # immediately instead of waiting until the host has been up six hours.
        if (
            self._firmware_manifest_last_attempt is not None
            and now - self._firmware_manifest_last_attempt < retry_after
        ):
            return
        self._firmware_manifest_last_attempt = now
        try:
            release = await async_fetch_firmware_manifest(
                self.hass, self.firmware_manifest_url
            )
        except FirmwareManifestError:
            # URLs and arbitrary exception text can carry credentials, signed
            # query parameters or tokens in paths. Do not retain or log them.
            self._firmware_manifest_last_error = "manifest_fetch_failed"
            _LOGGER.warning("Could not refresh Alnor BRDG firmware manifest")
            return
        self._firmware_release = release
        self._firmware_manifest_last_checked = datetime.now(timezone.utc).isoformat()
        self._firmware_manifest_last_error = None

        cache = {
            "source_url": self.firmware_manifest_url,
            "latest_version": release.latest_version,
            "release_url": release.release_url,
            "release_summary": release.release_summary,
            "published_at": release.published_at,
        }
        if self.entry.data.get(CONF_FIRMWARE_MANIFEST_CACHE) != cache:
            new_data = dict(self.entry.data)
            new_data[CONF_FIRMWARE_MANIFEST_CACHE] = cache
            self.hass.config_entries.async_update_entry(self.entry, data=new_data)

    @property
    def gateway_issue_id(self) -> str:
        """Return the stable Repairs issue ID for this config entry."""
        return f"{ISSUE_GATEWAY_UNREACHABLE_PREFIX}_{self.entry.entry_id}"

    def _async_create_gateway_issue(self) -> None:
        """Create an actionable Repairs issue after recovery has failed."""
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self.gateway_issue_id,
            is_fixable=False,
            is_persistent=False,
            severity=ir.IssueSeverity.ERROR,
            translation_key="gateway_unreachable",
            translation_placeholders={
                "host": self.host,
                "mac": self.mac.upper(),
            },
        )

    def _async_delete_gateway_issue(self) -> None:
        """Remove the gateway Repairs issue when communication is restored."""
        ir.async_delete_issue(self.hass, DOMAIN, self.gateway_issue_id)

    def _invalid_rf_issue_id(self, uid: int) -> str:
        """Return a stable Repairs issue ID for one invalid RF identity."""
        return f"{ISSUE_INVALID_RF_PREFIX}_{self.entry.entry_id}_{uid}"

    def _async_create_invalid_rf_issue(self, uid: int, rf_address: int) -> None:
        """Report an invalid RF identity that requires user intervention."""
        self._invalid_rf_issue_uids.add(uid)
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self._invalid_rf_issue_id(uid),
            is_fixable=False,
            is_persistent=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="invalid_rf_identity",
            translation_placeholders={
                "uid": str(uid),
                "rf_address": f"0x{rf_address:08X}",
            },
        )

    def _async_delete_invalid_rf_issue(self, uid: int) -> None:
        """Remove an RF identity issue after the device reports a valid address."""
        self._invalid_rf_issue_uids.discard(uid)
        ir.async_delete_issue(self.hass, DOMAIN, self._invalid_rf_issue_id(uid))

    async def async_shutdown(self) -> None:
        """Cancel integration-owned tasks before unloading the config entry."""
        current_task = asyncio.current_task()
        if (
            self._binding_task
            and self._binding_task is not current_task
            and not self._binding_task.done()
        ):
            self._binding_task.cancel()
            try:
                await self._binding_task
            except asyncio.CancelledError:
                pass
        self._binding_task = None
        tasks = list(self._vmd_setting_tasks.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self._vmd_setting_tasks.clear()
        await super().async_shutdown()

    async def async_recover_gateway(self, *, force: bool = False) -> bool:
        """Find this BRDG by MAC, update its IP and rebuild the Modbus client."""
        generation = self._recovery_generation
        async with self._recovery_lock:
            if generation != self._recovery_generation:
                return True  # Another concurrent caller already recovered it.
            now = time.monotonic()
            if (
                not force
                and self._last_recovery_attempt is not None
                and now - self._last_recovery_attempt < self.recovery_cooldown_seconds
            ):
                return False
            self._last_recovery_attempt = now

            gateway = await find_brdg_by_mac(
                self.hass,
                self.mac,
                self.port,
                preferred_host=self.host,
            )
            if gateway is None or normalize_mac(gateway.mac) != self.mac:
                _LOGGER.warning(
                    "Automatic recovery could not find Alnor BRDG MAC %s",
                    self.mac,
                )
                self._async_create_gateway_issue()
                return False

            old_host = self.host
            tasks = [task for task in self._vmd_setting_tasks.values() if not task.done()]
            self._vmd_setting_tokens.clear()
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            self._vmd_settings_next_read.clear()
            self._boost_initial_read_success.clear()
            self.host = gateway.host
            self.port = gateway.port
            # Keep the same transport and its serialization lock. Replacing
            # the client could overlap an old RF mailbox request with a new one.
            self.client.host, self.client.port = self.host, self.port
            self._recovery_generation += 1

            new_data = dict(self.entry.data)
            new_data.update(
                {
                    CONF_HOST: self.host,
                    CONF_PORT: self.port,
                    CONF_MAC: self.mac,
                }
            )
            self.hass.config_entries.async_update_entry(
                self.entry,
                data=new_data,
                title=f"Alnor BRDG ({self.host})",
            )

            # Keep the device registry URL/name in sync without changing the
            # stable MAC-based device identifier or any entity unique IDs.
            device_registry = dr.async_get(self.hass)
            hub_device = get_entry_device(device_registry, self.entry.entry_id,
                                          (DOMAIN, f"brdg_{self.gateway_identity}"))
            if hub_device is not None:
                device_registry.async_update_device(
                    hub_device.id,
                    name=f"Alnor BRDG ({self.host})",
                )

            # Repairs is cleared only after a complete data read succeeds.
            if old_host != self.host:
                _LOGGER.info(
                    "Recovered Alnor BRDG %s after DHCP address change: %s -> %s",
                    self.mac,
                    old_host,
                    self.host,
                )
            else:
                _LOGGER.info(
                    "Rediscovered Alnor BRDG %s at %s",
                    self.mac,
                    self.host,
                )
            return True

    async def async_set_vmd_mode(self, uid: int, mode: int, duration: int | None = None) -> None:
        """Validate the HA device and delegate serialized mode commands."""
        if self.data.get('devices', {}).get(uid, {}).get('device_type') != 'vmd':
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="invalid_vmd_target")
        if mode not in (0, 1, 2, 3, 4, 5, 7):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="invalid_mode",
                                         translation_placeholders={"mode": str(mode)})
        try:
            await self.device_api.async_set_vmd_mode(uid, mode, duration)
        except ValueError as err:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="invalid_timed_duration") from err

    async def async_write_register(
        self, unit_id: int, address: int, value: int
    ) -> None:
        """Write one register and retry once after MAC-based IP recovery."""
        try:
            await self.client.write_register(unit_id, address, value)
            return
        except AlnorModbusError as first_error:
            if not await self.async_recover_gateway():
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="command_failed",
                ) from first_error
        try:
            await self.client.write_register(unit_id, address, value)
        except AlnorModbusError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
            ) from err

    async def async_write_registers(
        self, unit_id: int, address: int, values: list[int]
    ) -> None:
        """Write consecutive registers and retry once after IP recovery."""
        try:
            await self.client.write_registers(unit_id, address, values)
            return
        except AlnorModbusError as first_error:
            if not await self.async_recover_gateway():
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="command_failed",
                ) from first_error
        try:
            await self.client.write_registers(unit_id, address, values)
        except AlnorModbusError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
            ) from err

    async def async_set_binding_model(self, model: str) -> None:
        """Store the model selected for the next binding operation."""
        if model not in BINDING_PRODUCTS:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_binding_model",
                translation_placeholders={"model": model},
            )
        self.binding_model = model
        options = dict(self.entry.options)
        options[CONF_BINDING_MODEL] = model
        self.hass.config_entries.async_update_entry(self.entry, options=options)
        self.async_update_listeners()

    @property
    def occupied_uids(self) -> set[int]:
        """Return UIDs currently reported as occupied by the BRDG."""
        if not self.data:
            return set()
        return {int(uid) for uid in self.data.get("hub", {}).get("uids", [])}

    @property
    def available_binding_uids(self) -> list[int]:
        """Return UIDs that can be selected for a new binding."""
        occupied = self.occupied_uids
        return [uid for uid in range(2, 248) if uid not in occupied]

    def _store_binding_uid(self, uid: int) -> None:
        """Persist the selected binding UID."""
        self.binding_uid = uid
        options = dict(self.entry.options)
        options[CONF_BINDING_UID] = uid
        self.hass.config_entries.async_update_entry(self.entry, options=options)
        self.async_update_listeners()

    async def async_set_binding_uid(self, uid: int) -> None:
        """Store a free UID selected for the next binding operation."""
        if not 2 <= uid <= 247:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="uid_out_of_range",
            )
        if uid in self.occupied_uids:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="uid_already_occupied",
                translation_placeholders={"uid": str(uid)},
            )
        self._store_binding_uid(uid)

    async def _async_read_bound_uids(self) -> list[int]:
        return await self.device_api.read_bound_uids()

    async def async_start_binding(self) -> None:
        """Start binding using the selected model and UID."""
        if self._binding_task and not self._binding_task.done():
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="binding_in_progress",
            )

        model = self.binding_model
        uid = self.binding_uid
        if int(BINDING_PRODUCTS[model]["product_id"]) not in VMD_PRODUCTS and any(
            device.get("device_type") == "vmd" and device.get("error_code") == 254
            for device in self.data.get("devices", {}).values()
        ):
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="recuperator_pairing_active",
            )

        # Re-read the BRDG immediately before binding. This prevents a stale HA
        # state or two open clients from assigning a UID that has just become busy.
        occupied = set(await self._async_read_bound_uids())
        if uid in occupied:
            await self.async_request_refresh()
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="uid_already_occupied",
                translation_placeholders={"uid": str(uid)},
            )

        product = BINDING_PRODUCTS[model]
        product_id = int(product["product_id"])
        binding_type = int(product["binding_type"])
        await self.device_api.start_binding(uid, product_id, binding_type)
        await self.async_request_refresh()

        self._binding_task = self.hass.async_create_task(
            self._async_watch_binding(),
            f"Alnor BRDG binding {self.host} UID {uid}",
        )

    async def async_abort_binding(self) -> None:
        """Abort an active binding operation."""
        if self._binding_task and not self._binding_task.done():
            self._binding_task.cancel()
            self._binding_task = None
        await self.device_api.abort_binding()
        await self.async_request_refresh()

    async def async_rescan_devices(self) -> None:
        """Refresh and reload platforms so newly bound UIDs create entities."""
        await self.async_refresh()
        await self.hass.config_entries.async_reload(self.entry.entry_id)

    async def _async_watch_binding(self) -> None:
        """Poll binding status and reload the entry after a successful bind."""
        try:
            # Remote binding can take several seconds. Poll briefly at 2 s intervals.
            for _ in range(30):
                await asyncio.sleep(2)
                await self.async_refresh()
                if not self.last_update_success:
                    continue
                status = self.data.get("hub", {}).get("binding_status")
                if status in (2, 4):
                    await self.hass.config_entries.async_reload(self.entry.entry_id)
                    return
                if status in (100, 101, 102, 103, 104, 105, 200, 201):
                    return
        except asyncio.CancelledError:
            raise
        finally:
            self._binding_task = None


    def _persist_boost_setting(
        self, rf_unique_id: str, key: str, value: float
    ) -> None:
        """Persist one confirmed Boost value in the config entry.

        The cache is keyed by RF identity rather than UID, because the same VMD
        may be rebound under a different Modbus address.
        """
        current = self.entry.data.get(CONF_BOOST_SETTING_CACHE, {})
        cache: dict[str, dict[str, float]] = {
            str(rf_id): dict(values)
            for rf_id, values in current.items()
            if isinstance(values, dict)
        } if isinstance(current, dict) else {}
        device_values = dict(cache.get(rf_unique_id, {}))
        normalized = round(float(value), 1)
        if device_values.get(key) == normalized:
            return
        device_values[key] = normalized
        cache[rf_unique_id] = device_values
        self.hass.config_entries.async_update_entry(
            self.entry,
            data={**self.entry.data, CONF_BOOST_SETTING_CACHE: cache},
        )

    async def _async_read_boost_settings(
        self, uid: int, rf_unique_id: str, *, force: bool = False
    ) -> dict[str, float]:
        """Initialize and retain Boost supply/exhaust values for one VMD.

        Tags 149 and 150 use the shared 409xx generic-setting mailbox and can
        require an RF round trip. They are therefore read once when the VMD is
        first seen after integration startup. Normal coordinator refreshes reuse
        the saved values and do not continuously query the two tags.

        If one initial tag read fails, only the missing tag is retried on the next
        coordinator refresh. ``force=True`` is reserved for an explicit fresh
        read, while normal writes use their own immediate readback path.
        """
        cached = self._boost_setting_cache.setdefault(rf_unique_id, {})
        requested = (
            ("boost_supply", BOOST_SUPPLY_TAG),
            ("boost_exhaust", BOOST_EXHAUST_TAG),
        )

        for key, tag in requested:
            marker = (rf_unique_id, key)
            if not force and marker in self._boost_initial_read_success:
                continue
            try:
                value = await self.device_api.read_percent_setting(uid, tag)
                cached[key] = value
                self._boost_initial_read_success.add(marker)
                self._persist_boost_setting(rf_unique_id, key, value)
                _LOGGER.debug(
                    "Initialized Boost setting UID %s RF %s tag %s to %.1f%%",
                    uid,
                    rf_unique_id,
                    tag,
                    value,
                )
            except AlnorModbusError as err:
                _LOGGER.warning(
                    "Initial Boost setting read failed for UID %s tag %s; "
                    "the missing value will be retried: %s",
                    uid,
                    tag,
                    err,
                )

        return dict(cached)

    async def async_write_generic_percent_setting(
        self, unit_id: int, tag: int, value: float
    ) -> float:
        """Write a 0.5%-resolution generic setting and confirm its readback."""
        if tag not in (BOOST_SUPPLY_TAG, BOOST_EXHAUST_TAG):
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
            )
        if not 0.0 <= float(value) <= 100.0:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="percentage_out_of_range",
            )

        try:
            confirmed = await self.device_api.write_percent_setting(unit_id, tag, value)
        except AlnorSettingVerificationError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
            ) from err
        except AlnorModbusError as first_error:
            if not await self.async_recover_gateway():
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="command_failed",
                ) from first_error
            try:
                confirmed = await self.device_api.write_percent_setting(unit_id, tag, value)
            except AlnorModbusError as err:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="command_failed",
                ) from err

        key = "boost_supply" if tag == BOOST_SUPPLY_TAG else "boost_exhaust"
        device = (
            self.data.get("devices", {}).get(unit_id, {}) if self.data else {}
        )
        rf_unique_id = str(device.get("rf_unique_id") or f"uid_{unit_id}")
        cache = self._boost_setting_cache.setdefault(rf_unique_id, {})
        cache[key] = confirmed
        self._boost_initial_read_success.add((rf_unique_id, key))
        self._persist_boost_setting(rf_unique_id, key, confirmed)
        if self.data and unit_id in self.data.get("devices", {}):
            self.data["devices"][unit_id][key] = confirmed
            self.async_update_listeners()
        return confirmed

    def _apply_vmd_settings(self, data: dict[str, Any]) -> None:
        """Refresh settings periodically, retaining the last confirmed snapshot."""
        active = {
            str(device["rf_unique_id"]): int(uid)
            for uid, device in data.get("devices", {}).items()
            if device.get("device_type") == "vmd" and device.get("rf_unique_id")
        }
        for rf_id, task in list(self._vmd_setting_tasks.items()):
            if (
                rf_id not in active
                or self._vmd_setting_uids.get(rf_id) != active[rf_id]
            ):
                task.cancel()
                self._vmd_setting_tokens.pop(rf_id, None)
                self._vmd_settings_next_read.pop(rf_id, None)
        now = time.monotonic()
        for rf_id, uid in active.items():
            device = data["devices"][uid]
            cache = self._vmd_setting_cache.setdefault(
                rf_id,
                {
                    "flow_settings": {},
                    "steering_read_status": "reading",
                    "settings_write_ready": False,
                },
            )
            device.update(cache)
            task = self._vmd_setting_tasks.get(rf_id)
            moved = self._vmd_setting_uids.get(rf_id) != uid
            if (
                task is None or task.done() or moved
            ) and now >= self._vmd_settings_next_read.get(rf_id, 0):
                self._vmd_setting_uids[rf_id] = uid
                self._vmd_setting_tokens[rf_id] = object()
                self._vmd_setting_tasks[rf_id] = self.hass.async_create_background_task(
                    self._async_load_vmd_settings(uid, rf_id),
                    f"Alnor CF settings {rf_id}",
                )
                # HA may eagerly complete a cached/mock read before assigning
                # this new coordinator snapshot to self.data.
                device.update(cache)
                if "absolute_maximum_flow" not in cache:
                    device.pop("absolute_maximum_flow", None)

    def _publish_vmd_settings(self, rf_id: str) -> None:
        cache = self._vmd_setting_cache[rf_id]
        for device in (self.data or {}).get("devices", {}).values():
            if str(device.get("rf_unique_id")) == rf_id:
                device.update(cache)
                if "absolute_maximum_flow" not in cache:
                    device.pop("absolute_maximum_flow", None)
                self.async_update_listeners()

    async def _async_load_vmd_settings(self, uid: int, rf_id: str) -> None:
        token = self._vmd_setting_tokens.get(rf_id)
        cache = self._vmd_setting_cache[rf_id]
        tag = 145
        async with self._vmd_settings_locks.setdefault(rf_id, asyncio.Lock()):
            if token is not self._vmd_setting_tokens.get(rf_id):
                return
            try:
                cache["steering_read_attempts"] = (
                    cache.get("steering_read_attempts", 0) + 1
                )
                method = await self.device_api.read_fan_steering_method(uid)
                if token is not self._vmd_setting_tokens.get(rf_id):
                    return
                if method != cache.get("fan_steering_method"):
                    if cache.get("fan_steering_method") is not None:
                        self._boost_initial_read_success.difference_update(
                            {(rf_id, "boost_supply"), (rf_id, "boost_exhaust")}
                        )
                    cache.update(
                        fan_steering_method=method,
                        flow_settings={},
                        settings_write_ready=False,
                    )
                    cache.pop("absolute_maximum_flow", None)
                cache["steering_read_status"] = "ready"
                self._publish_vmd_settings(rf_id)
                fresh = {"fan_steering_method": method, "flow_settings": {}}
                if method in FLOW_STEERING_METHODS:
                    tag = ABSOLUTE_MAXIMUM_FLOW_TAG
                    maximum = await self.device_api.read_flow_setting(uid, tag)
                    fresh["absolute_maximum_flow"] = maximum["value"]
                    for key, tag in FLOW_SETTING_TAGS.items():
                        fresh["flow_settings"][
                            key
                        ] = await self.device_api.read_flow_setting(uid, tag)
                if token is not self._vmd_setting_tokens.get(rf_id):
                    return
                cache.update(
                    fresh, settings_write_ready=True, steering_read_status="ready"
                )
                cache.pop("settings_read_error", None)
                cache.pop("settings_failed_tag", None)
                self._vmd_settings_next_read[rf_id] = (
                    time.monotonic() + VMD_SETTINGS_REFRESH_SECONDS
                )
                self._publish_vmd_settings(rf_id)
            except Exception as err:
                if token is not self._vmd_setting_tokens.get(rf_id):
                    return
                if cache.get("settings_read_error") != str(err):
                    _LOGGER.warning(
                        "VMD settings UID %s tag %s read failed; will retry: %s",
                        uid,
                        tag,
                        err,
                        exc_info=not isinstance(err, AlnorModbusError),
                    )
                cache.update(
                    settings_read_error=str(err),
                    settings_failed_tag=tag,
                    settings_write_ready=False,
                    steering_read_status="failed",
                )
                self._vmd_settings_next_read[rf_id] = (
                    time.monotonic() + VMD_SETTINGS_RETRY_SECONDS
                )
                self._publish_vmd_settings(rf_id)

    @staticmethod
    def _normalize_flow_value(
        setting: dict | None, limit: float | None, value: float
    ) -> float:
        if (
            not setting
            or type(limit) not in (int, float)
            or not math.isfinite(limit)
            or type(value) not in (int, float)
            or not math.isfinite(value)
            or not setting["minimum"] <= value <= min(setting["maximum"], limit)
        ):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="command_failed"
            )
        normalized = round(
            setting["minimum"]
            + round((value - setting["minimum"]) / setting["step"]) * setting["step"],
            3,
        )
        if not setting["minimum"] <= normalized <= min(setting["maximum"], limit):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="command_failed"
            )
        return normalized

    async def async_write_flow_setting(self, uid: int, key: str, value: float) -> float:
        device = (self.data or {}).get("devices", {}).get(uid, {})
        if (
            device.get("fan_steering_method") not in FLOW_STEERING_METHODS
            or key not in FLOW_SETTING_TAGS
            or device.get("settings_write_ready") is False
        ):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="command_failed"
            )
        self._normalize_flow_value(
            device.get("flow_settings", {}).get(key),
            device.get("absolute_maximum_flow"),
            value,
        )
        rf_id = str(device["rf_unique_id"])
        generation = self._recovery_generation
        async with self._vmd_settings_locks.setdefault(rf_id, asyncio.Lock()):

            def same_target():
                current = (self.data or {}).get("devices", {}).get(uid, {})
                return (
                    current.get("rf_unique_id") == rf_id
                    and not current.get("communication_error")
                    and generation == self._recovery_generation
                )

            if not same_target():
                raise ServiceValidationError(
                    translation_domain=DOMAIN, translation_key="command_failed"
                )
            cache = self._vmd_setting_cache[rf_id]
            try:
                # An external controller may have changed mode or limits since
                # the periodic read. Recheck all write constraints by RF tags.
                method = await self.device_api.read_fan_steering_method(uid)
                if not same_target():
                    raise ServiceValidationError(
                        translation_domain=DOMAIN, translation_key="command_failed"
                    )
                cache["fan_steering_method"] = method
                if method not in FLOW_STEERING_METHODS:
                    cache.update(flow_settings={}, settings_write_ready=False)
                    cache.pop("absolute_maximum_flow", None)
                    self._vmd_settings_next_read[rf_id] = 0
                    self._publish_vmd_settings(rf_id)
                    raise ServiceValidationError(
                        translation_domain=DOMAIN, translation_key="command_failed"
                    )
                maximum = await self.device_api.read_flow_setting(
                    uid, ABSOLUTE_MAXIMUM_FLOW_TAG
                )
                setting = await self.device_api.read_flow_setting(
                    uid, FLOW_SETTING_TAGS[key]
                )
                if not same_target():
                    raise ServiceValidationError(
                        translation_domain=DOMAIN, translation_key="command_failed"
                    )
                cache["absolute_maximum_flow"] = maximum["value"]
                cache["flow_settings"][key] = setting
                self._publish_vmd_settings(rf_id)
                normalized = self._normalize_flow_value(
                    setting, maximum["value"], value
                )
                confirmed = await self.device_api.write_flow_setting(
                    uid, FLOW_SETTING_TAGS[key], normalized
                )
            except (AlnorModbusError, ValueError) as err:
                cache["settings_write_ready"] = False
                self._vmd_settings_next_read[rf_id] = 0
                self._publish_vmd_settings(rf_id)
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="command_failed"
                ) from err
            if not same_target():
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="command_failed"
                )
            cache["flow_settings"][key]["value"] = confirmed
            self._publish_vmd_settings(rf_id)
            return confirmed

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch data and recover a changed DHCP address during normal runtime."""
        try:
            data = await self._async_fetch_data()
        except UpdateFailed:
            self._consecutive_update_failures += 1
            if self._consecutive_update_failures >= self.recovery_failure_threshold:
                recovered = await self.async_recover_gateway()
                if recovered:
                    try:
                        data = await self._async_fetch_data()
                    except UpdateFailed:
                        # The recovered host did not produce valid data after all;
                        # keep the coordinator unavailable and retry normally.
                        self._async_create_gateway_issue()
                        raise
                else:
                    raise
            else:
                raise

        self._consecutive_update_failures = 0
        self._async_delete_gateway_issue()
        await self._async_refresh_firmware_manifest_if_due()
        hub = data.get("hub", {})
        latest = self._effective_latest_firmware_version
        hub["latest_firmware_version"] = latest
        installed = hub.get("firmware_version")
        hub["firmware_is_current"] = (
            int(installed) >= latest
            if installed is not None and latest is not None
            else None
        )
        self._apply_firmware_manifest_metadata(hub)
        self._apply_vmd_settings(data)
        return data

    async def _async_fetch_data(self) -> dict[str, Any]:
        """Read one complete BRDG/VMD snapshot from the current host."""
        try:
            hub = await self.device_api.read_hub()
            firmware_raw = hub['firmware_raw']
            firmware_version = hub['firmware_version']
            firmware_feature_version = hub['firmware_feature_version']
            binding_status = hub['binding_status']
            reported_bound_count = hub['reported_bound_count']
            uids = hub['uids']

            for stale_issue_uid in self._invalid_rf_issue_uids - set(uids):
                self._async_delete_invalid_rf_issue(stale_issue_uid)

            # Keep the selector on a valid free address. After a successful bind
            # the just-used UID becomes occupied, so automatically advance to the
            # first available UID instead of leaving a forbidden value selected.
            if self.binding_uid in uids:
                next_free = next(
                    (candidate for candidate in range(2, 248) if candidate not in uids),
                    None,
                )
                if next_free is not None:
                    self._store_binding_uid(next_free)

            devices: dict[int, dict[str, Any]] = {}
            for uid in uids:
                # Read identity first. Do not discard the whole device merely because
                # one optional/runtime register is temporarily unavailable.
                try:
                    rf_address, product = await self.device_api.read_identity(uid)
                except AlnorModbusError as err:
                    _LOGGER.warning(
                        "Could not read product identity for UID %s: %s", uid, err
                    )
                    devices[uid] = {
                        "uid": uid,
                        "product_id": 0,
                        "model": f"RF device UID {uid}",
                        "supported": False,
                        "communication_error": True,
                    }
                    continue

                if rf_address in INVALID_RF_ADDRESSES:
                    self._async_create_invalid_rf_issue(uid, rf_address)
                    _LOGGER.warning(
                        "Ignoring invalid RF identity 0x%08X reported at UID %s",
                        rf_address,
                        uid,
                    )
                    devices[uid] = {
                        "uid": uid,
                        "product_id": product,
                        "model": f"RF device UID {uid} (invalid RF address)",
                        "supported": False,
                        "identity_error": True,
                        "communication_error": False,
                    }
                    continue

                self._async_delete_invalid_rf_issue(uid)
                rf_unique_id = f"{rf_address:08x}"
                if rf_unique_id in self.entry.data.get(CONF_IGNORED_RF_DEVICES, []):
                    continue
                if product not in SUPPORTED_PRODUCTS:
                    devices[uid] = {
                        "uid": uid,
                        "product_id": product,
                        "model": f"Unsupported device 0x{product:08X}",
                        "supported": False,
                        "rf_unique_id": rf_unique_id,
                        "rf_address": rf_address,
                    }
                    continue

                device: dict[str, Any] = {
                    "uid": uid,
                    "product_id": product,
                    "model": SUPPORTED_PRODUCTS[product],
                    "supported": True,
                    "rf_unique_id": rf_unique_id,
                    "rf_address": rf_address,
                    "device_type": (
                        "vmd" if product in VMD_PRODUCTS else
                        "vmi_co2_sensor" if product in VMI_CO2_SENSOR_PRODUCTS else
                        "vms_co2_sensor" if product in VMS_CO2_SENSOR_PRODUCTS else
                        "humidity_sensor" if product in HUMIDITY_SENSOR_PRODUCTS else
                        "generic"
                    ),
                    "current_uid": uid,
                    "product_type_hex": f"0x{product:08X}",
                }

                device.update(await self.device_api.read_device(uid, product))
                if product in VMD_PRODUCTS:
                    previous = next((item for item in (self.data or {}).get("devices", {}).values()
                                     if item.get("rf_unique_id") == rf_unique_id), {})
                    speed_settings = await self.device_api.read_speed_settings(uid)
                    for key in ("standby_supply", "standby_exhaust", "low_supply", "low_exhaust",
                                "medium_supply", "medium_exhaust", "high_supply", "high_exhaust"):
                        if key in speed_settings:
                            device[key] = speed_settings[key]
                        elif key in previous:
                            device[key] = previous[key]
                    boost_settings = await self._async_read_boost_settings(uid, rf_unique_id)
                    for key in ("boost_supply", "boost_exhaust"):
                        if key in boost_settings:
                            device[key] = boost_settings[key]
                        elif key in previous:
                            device[key] = previous[key]

                devices[uid] = device

            # A stale BRDG binding may temporarily expose the same physical RF
            # device under two UIDs. Keep the newly assigned UID and drop the old
            # one before platforms create duplicate entities.
            previous_rf_map = {
                str(rf_id): int(mapped_uid)
                for rf_id, mapped_uid in self.entry.data.get(CONF_RF_UID_MAP, {}).items()
            }
            uids, duplicate_removals = deduplicate_rf_devices(
                devices, uids, previous_rf_map
            )
            for rf_id, stale_uid, keep_uid in duplicate_removals:
                _LOGGER.info(
                    "Removed stale duplicate RF device %s at UID %s; active UID is %s",
                    rf_id,
                    stale_uid,
                    keep_uid,
                )

            # A device may have been removed in HA while this snapshot awaited
            # Modbus reads. Recheck the persisted list before publishing it.
            ignored = set(self.entry.data.get(CONF_IGNORED_RF_DEVICES, []))
            devices = {
                uid: device
                for uid, device in devices.items()
                if device.get("rf_unique_id") not in ignored
            }

            return {
                "hub": {
                    "host": self.host,
                    "port": self.port,
                    "mac": self.mac,
                    "product_id": BRDG_PRODUCT_ID,
                    "firmware_raw": firmware_raw,
                    "firmware_version": firmware_version,
                    "firmware_feature_version": firmware_feature_version,
                    "latest_firmware_version": self._effective_latest_firmware_version,
                    "firmware_is_current": (
                        firmware_version >= self._effective_latest_firmware_version
                        if self._effective_latest_firmware_version is not None
                        else None
                    ),
                    "binding_status": binding_status,
                    "bound_count": len(uids),
                    "reported_bound_count": reported_bound_count,
                    "uids": uids,
                    "binding_model": self.binding_model,
                    "binding_uid": self.binding_uid,
                },
                "devices": devices,
            }
        except (AlnorModbusError, OSError) as err:
            raise UpdateFailed(f"Communication with Alnor BRDG failed: {err}") from err
