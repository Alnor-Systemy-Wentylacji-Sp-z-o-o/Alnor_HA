"""Coordinator for Alnor BRDG and connected RF devices."""
from __future__ import annotations

import asyncio
import logging
import struct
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
    BIND_ABORT,
    BINDING_PRODUCTS,
    BOOST_EXHAUST_TAG,
    BOOST_SUPPLY_TAG,
    BRDG_PRODUCT_ID,
    BRDG_UNIT_ID,
    BRDG_FIRMWARE_REGISTER,
    CONF_BINDING_MODEL,
    CONF_BINDING_UID,
    CONF_BOOST_SETTING_CACHE,
    CONF_FIRMWARE_MANIFEST_CACHE,
    CONF_FIRMWARE_MANIFEST_URL,
    CONF_LATEST_BRDG_FIRMWARE_VERSION,
    CO2_SENSOR_PRODUCTS,
    VMI_CO2_SENSOR_PRODUCTS,
    VMS_CO2_SENSOR_PRODUCTS,
    ZONING_PRODUCTS,
    HUMIDITY_SENSOR_PRODUCTS,
    DEFAULT_BINDING_MODEL,
    DEFAULT_BINDING_UID,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_RECOVERY_COOLDOWN_SECONDS,
    DEFAULT_RECOVERY_FAILURE_THRESHOLD,
    DOMAIN,
    INVALID_RF_ADDRESSES,
    PRODUCT_REGISTER,
    RF_UNIQUE_ADDRESS_REGISTER,
    REG_BIND_ACTION,
    REG_BIND_PRODUCT,
    REG_BINDING_STATUS,
    REG_BOUND_COUNT,
    REG_BOUND_UIDS,
    CONF_MAC,
    CONF_RF_UID_MAP,
    CONF_SCAN_INTERVAL,
    CONF_RECOVERY_FAILURE_THRESHOLD,
    CONF_RECOVERY_COOLDOWN_SECONDS,
    ISSUE_GATEWAY_UNREACHABLE_PREFIX,
    ISSUE_INVALID_RF_PREFIX,
    FIRMWARE_MANIFEST_REFRESH_SECONDS,
    FIRMWARE_MANIFEST_RETRY_SECONDS,
    GENERIC_PERCENT_DATA_TYPE,
    GENERIC_PERCENT_RESOLUTION,
    SUPPORTED_PRODUCTS,
    VMD_PRODUCTS,
)
from .firmware_manifest import (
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
from .scanner import find_brdg_by_mac, normalize_mac

_LOGGER = logging.getLogger(__name__)


def _product_id(words: list[int]) -> int:
    return words[0] | (words[1] << 16)


def _float32(words: list[int], offset: int) -> float | None:
    """Decode Alnor low-word-first IEEE754 float."""
    low_word = words[offset]
    high_word = words[offset + 1]
    if low_word == 0x7FFF or high_word == 0x7FFF:
        return None
    return round(struct.unpack(">f", struct.pack(">HH", high_word, low_word))[0], 2)


def _generic_uint32(words: list[int], offset: int) -> int:
    """Decode a generic-setting value stored low-word first."""
    return int(words[offset]) | (int(words[offset + 1]) << 16)


def _decode_generic_percent_setting(words: list[int]) -> dict[str, float | int]:
    """Decode a generic 0x0F percentage setting returned by registers 40901-40910."""
    if len(words) != 10:
        raise AlnorModbusError("Generic setting response must contain 10 registers")
    data_type = int(words[8]) & 0xFF
    if data_type != GENERIC_PERCENT_DATA_TYPE:
        raise AlnorModbusError(
            f"Unsupported generic percentage data type 0x{data_type:02X}"
        )
    return {
        "value": round(_generic_uint32(words, 0) * GENERIC_PERCENT_RESOLUTION, 1),
        "minimum": round(_generic_uint32(words, 2) * GENERIC_PERCENT_RESOLUTION, 1),
        "maximum": round(_generic_uint32(words, 4) * GENERIC_PERCENT_RESOLUTION, 1),
        "step": round(_generic_uint32(words, 6) * GENERIC_PERCENT_RESOLUTION, 1),
        "data_type": data_type,
    }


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
        self._firmware_manifest_last_attempt = 0.0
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
        self._consecutive_update_failures = 0
        self._last_recovery_attempt = 0.0
        self._recovery_lock = asyncio.Lock()
        self.filter_reset_optimistic: dict[int, dict[str, int | None]] = {}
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
            self._firmware_manifest_last_attempt = 0.0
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
    def _effective_latest_firmware_version(self) -> int | None:
        """Return remote release version, with legacy manual value as fallback."""
        if self._firmware_release is not None:
            return self._firmware_release.latest_version
        if self._legacy_latest_brdg_firmware_version > 0:
            return self._legacy_latest_brdg_firmware_version
        return None

    def _apply_firmware_manifest_metadata(self, hub: dict[str, Any]) -> None:
        """Expose cached firmware source metadata without performing I/O."""
        release = self._firmware_release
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
        if now - self._firmware_manifest_last_attempt < retry_after:
            return
        self._firmware_manifest_last_attempt = now
        try:
            release = await async_fetch_firmware_manifest(
                self.hass, self.firmware_manifest_url
            )
        except FirmwareManifestError as err:
            self._firmware_manifest_last_error = str(err)
            _LOGGER.warning(
                "Could not refresh Alnor BRDG firmware manifest from %s: %s",
                self.firmware_manifest_url,
                err,
            )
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
        await super().async_shutdown()

    async def async_recover_gateway(self, *, force: bool = False) -> bool:
        """Find this BRDG by MAC, update its IP and rebuild the Modbus client."""
        async with self._recovery_lock:
            now = time.monotonic()
            if (
                not force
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
            if gateway is None:
                _LOGGER.warning(
                    "Automatic recovery could not find Alnor BRDG MAC %s",
                    self.mac,
                )
                self._async_create_gateway_issue()
                return False

            old_host = self.host
            self.host = gateway.host
            self.port = gateway.port
            self.client = AlnorModbusClient(self.host, self.port)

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
            hub_device = device_registry.async_get_device(
                identifiers={(DOMAIN, f"brdg_{self.gateway_identity}")}
            )
            if hub_device is not None:
                device_registry.async_update_device(
                    hub_device.id,
                    name=f"Alnor BRDG ({self.host})",
                )

            self._async_delete_gateway_issue()
            if old_host != self.host:
                _LOGGER.info(
                    "Recovered Alnor BRDG %s after DHCP address change: %s -> %s",
                    self.mac,
                    old_host,
                    self.host,
                )
            else:
                _LOGGER.info(
                    "Re-established Modbus client for Alnor BRDG %s at %s",
                    self.mac,
                    self.host,
                )
            return True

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
        """Read the occupied UID list directly from the BRDG."""
        result = await self.client.read_batch(
            [("bound_count", BRDG_UNIT_ID, REG_BOUND_COUNT, 1)]
        )
        count = min(int(result["bound_count"][0]), 32)
        if not count:
            return []
        uid_data = await self.client.read_batch(
            [("uids", BRDG_UNIT_ID, REG_BOUND_UIDS, count)]
        )
        return [int(uid) for uid in uid_data["uids"] if 2 <= int(uid) <= 247]

    async def async_start_binding(self) -> None:
        """Start binding using the selected model and UID."""
        if self._binding_task and not self._binding_task.done():
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="binding_in_progress",
            )

        model = self.binding_model
        uid = self.binding_uid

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
        low_word = product_id & 0xFFFF
        high_word = (product_id >> 16) & 0xFFFF
        command = (uid << 8) | binding_type

        await self.async_write_registers(
            BRDG_UNIT_ID, REG_BIND_PRODUCT, [low_word, high_word]
        )
        await asyncio.sleep(0.3)
        await self.async_write_register(BRDG_UNIT_ID, REG_BIND_ACTION, command)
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
        await self.async_write_register(BRDG_UNIT_ID, REG_BIND_ACTION, BIND_ABORT)
        await self.async_request_refresh()

    async def async_test_unbind(self, uid: int, command_type: int) -> None:
        """Experimentally test a candidate BRDG unbind command for one UID.

        This is intentionally conservative: it snapshots the BRDG UID list,
        sends exactly one candidate command to register 43004, then verifies
        whether only the requested UID disappeared. If the UID is still bound,
        the normal binding-abort command is sent to clear any transient state.
        """
        if command_type not in (2, 4):
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_unbind_test_method",
            )

        before = set(await self._async_read_bound_uids())
        if uid not in before:
            await self.async_request_refresh()
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="uid_not_bound",
                translation_placeholders={"uid": str(uid)},
            )

        command = (uid << 8) | command_type
        _LOGGER.warning(
            "TEST BUILD: trying candidate unbind command 0x%04X for UID %s "
            "(method %s)",
            command,
            uid,
            "A" if command_type == 2 else "B",
        )
        await self.async_write_register(BRDG_UNIT_ID, REG_BIND_ACTION, command)

        after = before
        for delay in (0.75, 1.5, 3.0):
            await asyncio.sleep(delay)
            after = set(await self._async_read_bound_uids())
            if uid not in after:
                break

        if uid in after:
            # The candidate did not remove the requested binding. Clear any
            # operation it may have started before returning control to HA.
            try:
                await self.async_write_register(
                    BRDG_UNIT_ID, REG_BIND_ACTION, BIND_ABORT
                )
            except HomeAssistantError:
                _LOGGER.warning(
                    "TEST BUILD: candidate unbind command for UID %s had no "
                    "visible effect and the follow-up abort failed",
                    uid,
                )
            await self.async_request_refresh()
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="unbind_test_no_effect",
                translation_placeholders={
                    "uid": str(uid),
                    "method": "A" if command_type == 2 else "B",
                },
            )

        unexpected_removed = sorted(before - after - {uid})
        unexpected_added = sorted(after - before)
        if unexpected_removed or unexpected_added:
            _LOGGER.warning(
                "TEST BUILD: UID %s disappeared after candidate unbind command, "
                "but the BRDG UID list also changed unexpectedly; removed=%s "
                "added=%s",
                uid,
                unexpected_removed,
                unexpected_added,
            )
        else:
            _LOGGER.warning(
                "TEST BUILD: candidate unbind method %s removed UID %s "
                "successfully",
                "A" if command_type == 2 else "B",
                uid,
            )

        # Reload so the now-unbound RF device and its entities disappear from
        # Home Assistant and the freed UID becomes selectable for binding.
        await self.hass.config_entries.async_reload(self.entry.entry_id)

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


    async def _async_read_speed_settings(self, uid: int) -> dict[str, int]:
        """Read VMD mode speed settings, with a per-register fallback.

        Some BRDG/VMD firmware combinations temporarily reject the first
        multi-register read after an entry reload or a fresh RF binding.
        Reading each register separately is slower, but makes the initial
        state deterministic instead of waiting for the first user write.
        """
        keys = (
            "standby_supply",
            "standby_exhaust",
            "low_supply",
            "low_exhaust",
            "medium_supply",
            "medium_exhaust",
            "high_supply",
            "high_exhaust",
        )

        try:
            result = await self.client.read_batch(
                [("speed_settings", uid, 42001, 8)]
            )
            values = result["speed_settings"]
            return dict(zip(keys, values, strict=True))
        except AlnorModbusError as block_error:
            _LOGGER.debug(
                "Block speed-setting read failed for UID %s; trying individual "
                "registers: %s",
                uid,
                block_error,
            )

        values: dict[str, int] = {}
        for offset, key in enumerate(keys):
            register = 42001 + offset
            last_error: AlnorModbusError | None = None
            for attempt in range(3):
                try:
                    result = await self.client.read_batch(
                        [(key, uid, register, 1)]
                    )
                    values[key] = result[key][0]
                    break
                except AlnorModbusError as err:
                    last_error = err
                    if attempt < 2:
                        await asyncio.sleep(0.4 * (attempt + 1))
            else:
                _LOGGER.debug(
                    "Initial speed-setting read failed for UID %s register %s: %s",
                    uid,
                    register,
                    last_error,
                )

        return values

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
                words = await self.client.read_setting_by_tag(
                    uid,
                    tag,
                    expected_data_type=GENERIC_PERCENT_DATA_TYPE,
                    response_timeout=20.0,
                )
                decoded = _decode_generic_percent_setting(words)
                value = float(decoded["value"])
                if not 0.0 <= value <= 100.0:
                    raise AlnorModbusError(
                        f"Boost setting tag {tag} returned out-of-range value {value}"
                    )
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

        normalized = round(float(value) / GENERIC_PERCENT_RESOLUTION) * GENERIC_PERCENT_RESOLUTION
        normalized = round(normalized, 1)
        raw_value = int(round(normalized / GENERIC_PERCENT_RESOLUTION))

        async def _write_and_readback() -> float:
            await self.client.write_setting_by_tag(unit_id, tag, raw_value, 0)
            confirmed: float | None = None
            for delay in (0.0, 0.3, 0.7, 1.5):
                if delay:
                    await asyncio.sleep(delay)
                words = await self.client.read_setting_by_tag(
                    unit_id,
                    tag,
                    expected_data_type=GENERIC_PERCENT_DATA_TYPE,
                    response_timeout=20.0,
                )
                try:
                    decoded = _decode_generic_percent_setting(words)
                except AlnorModbusError as err:
                    raise AlnorSettingVerificationError(str(err)) from err
                confirmed = float(decoded["value"])
                if abs(confirmed - normalized) <= 0.01:
                    return confirmed
            raise AlnorSettingVerificationError(
                f"Setting tag {tag} readback mismatch: requested {normalized}, "
                f"received {confirmed}"
            )

        try:
            confirmed = await _write_and_readback()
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
                confirmed = await _write_and_readback()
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
                        raise
                    self._consecutive_update_failures = 0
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
                    return data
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
        return data

    async def _async_fetch_data(self) -> dict[str, Any]:
        """Read one complete BRDG/VMD snapshot from the current host."""
        try:
            hub = await self.client.read_batch(
                [
                    ("product", BRDG_UNIT_ID, PRODUCT_REGISTER, 2),
                    ("firmware", BRDG_UNIT_ID, BRDG_FIRMWARE_REGISTER, 1),
                    ("binding", BRDG_UNIT_ID, REG_BINDING_STATUS, 2),
                ]
            )
            if _product_id(hub["product"]) != BRDG_PRODUCT_ID:
                raise UpdateFailed("The configured host is not an Alnor BRDG-02EM23")

            firmware_raw = int(hub["firmware"][0])
            firmware_version = firmware_raw & 0xFF
            firmware_feature_version = (firmware_raw >> 8) & 0xFF

            binding_status, bound_count = hub["binding"]
            bound_count = min(bound_count, 32)
            reported_bound_count = bound_count
            uids: list[int] = []
            if bound_count:
                uid_data = await self.client.read_batch(
                    [("uids", BRDG_UNIT_ID, REG_BOUND_UIDS, bound_count)]
                )
                uids = [uid for uid in uid_data["uids"] if 2 <= uid <= 247]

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
                    identity = await self.client.read_batch(
                        [("identity", uid, RF_UNIQUE_ADDRESS_REGISTER, 4)]
                    )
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

                identity_words = identity["identity"]
                rf_address = _product_id(identity_words[0:2])
                product = _product_id(identity_words[2:4])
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
                        "zoning" if product in ZONING_PRODUCTS else
                        "generic"
                    ),
                    "current_uid": uid,
                    "product_type_hex": f"0x{product:08X}",
                }

                if product in ZONING_PRODUCTS:
                    # No zoning-specific live register map is known yet. Read only
                    # common RF-node metadata so the paired board is represented as
                    # a stable Home Assistant device without guessing its I/O map.
                    try:
                        common = await self.client.read_batch(
                            [("firmware", uid, 40004, 1)]
                        )
                        firmware_raw = int(common["firmware"][0])
                        device["firmware_version"] = firmware_raw & 0xFF
                        device["firmware_feature_version"] = (
                            firmware_raw >> 8
                        ) & 0xFF
                    except AlnorModbusError as err:
                        _LOGGER.debug(
                            "Zoning board firmware read failed for UID %s: %s",
                            uid,
                            err,
                        )

                # Status registers differ by product family.
                # VMI-02MC02 exposes only 41000 (CO2) and has no 401xx block.
                # VMS-02C05 and VMS-02HB04 expose 40101..40104.
                if product in VMS_CO2_SENSOR_PRODUCTS or product in HUMIDITY_SENSOR_PRODUCTS:
                    try:
                        status_parts = await self.client.read_batch([
                            ("rf", uid, 40101, 1),
                            ("battery", uid, 40102, 1),
                            ("fault", uid, 40103, 1),
                            ("value_error", uid, 40104, 1),
                        ])
                        battery = status_parts["battery"][0]
                        device.update(
                            rf_status=status_parts["rf"][0],
                            battery_status=None if battery == 0xFFFF else battery,
                            fault_status=status_parts["fault"][0],
                            value_error_status=status_parts["value_error"][0],
                        )
                    except AlnorModbusError as err:
                        _LOGGER.debug("Status read failed for UID %s: %s", uid, err)

                if product in VMI_CO2_SENSOR_PRODUCTS:
                    # VMI-02MC02: only register 41000, UINT16 CO2 value [ppm].
                    try:
                        result = await self.client.read_batch([("co2", uid, 41000, 1)])
                        device["co2"] = result["co2"][0]
                    except AlnorModbusError as err:
                        _LOGGER.debug("VMI-02MC02 CO2 read failed for UID %s: %s", uid, err)

                elif product in VMS_CO2_SENSOR_PRODUCTS:
                    # VMS-02C05: 41000 CO2 [ppm], 41001 demand based on CO2 [%].
                    try:
                        result = await self.client.read_batch([
                            ("co2", uid, 41000, 1),
                            ("ventilation_demand", uid, 41001, 1),
                        ])
                        raw_co2 = result["co2"][0]
                        raw_demand = result["ventilation_demand"][0]
                        device["co2_raw"] = raw_co2
                        device["co2"] = raw_co2 if raw_co2 < 0x7FFF else None
                        device["co2_sensor_error"] = raw_co2 >= 0x8000
                        device["ventilation_demand"] = (
                            raw_demand if 0 <= raw_demand <= 100 else None
                        )
                    except AlnorModbusError as err:
                        _LOGGER.debug("VMS-02C05 live-data read failed for UID %s: %s", uid, err)

                elif product in HUMIDITY_SENSOR_PRODUCTS:
                    # VMS-02HB04 register map:
                    # 41000-41001 FLOAT32 indoor temperature [deg C]
                    # 41002       UINT16  indoor relative humidity [%]
                    # 41003-41004 FLOAT32 dew point [deg C]
                    # 41005       UINT16  ventilation demand based on RH [%]
                    # FLOAT32 values use the Alnor low-word-first word order.
                    try:
                        live = await self.client.read_batch(
                            [
                                ("temperature", uid, 41000, 2),
                                ("humidity", uid, 41002, 1),
                                ("dew_point", uid, 41003, 2),
                                ("ventilation_demand", uid, 41005, 1),
                            ]
                        )
                        temperature = _float32(live["temperature"], 0)
                        dew_point = _float32(live["dew_point"], 0)
                        raw_rh = live["humidity"][0]
                        raw_demand = live["ventilation_demand"][0]

                        device["temperature"] = (
                            temperature
                            if temperature is not None and temperature > -273.15
                            else None
                        )
                        device["humidity_raw"] = raw_rh
                        device["humidity"] = raw_rh if 0 <= raw_rh <= 100 else None
                        device["humidity_sensor_error"] = raw_rh > 100
                        device["dew_point"] = (
                            dew_point
                            if dew_point is not None and dew_point > -273.15
                            else None
                        )
                        device["ventilation_demand"] = (
                            raw_demand if 0 <= raw_demand <= 100 else None
                        )
                    except (AlnorModbusError, IndexError, struct.error) as err:
                        _LOGGER.debug("VMS-02HB04 live-data read failed for UID %s: %s", uid, err)

                elif product in VMD_PRODUCTS:
                    # VMD runtime data. Each optional block is isolated because some
                    # firmware versions temporarily reject unavailable registers.
                    try:
                        live_data = await self.client.read_batch(
                            [("live", uid, 41000, 28)]
                        )
                        live = live_data["live"]
                        device.update(
                            actual_mode=live[0],
                            exhaust_fan=live[1],
                            supply_fan=live[2],
                            error_code=live[3],
                            timer_remaining=live[4],
                            indoor_temperature=_float32(live, 5),
                            outdoor_temperature=_float32(live, 7),
                            exhaust_temperature=_float32(live, 9),
                            supply_temperature=_float32(live, 11),
                            preheater_demand=None if live[13] == 0x00EF else live[13],
                            filter_dirty=bool(live[14]),
                            defrost=bool(live[15]),
                            bypass_position=live[16],
                            indoor_humidity=None if live[17] == 0x00EF else live[17],
                            outdoor_humidity=None if live[18] == 0x00EF else live[18],
                            supply_flow=_float32(live, 19),
                            exhaust_flow=_float32(live, 21),
                            air_quality=None if live[23] == 0x00EF else live[23],
                            co2=None if live[25] == 0x7FFF or live[25] >= 0x8000 else live[25],
                            secondary_heater_demand=None if live[26] == 0x00EF else live[26],
                            capabilities=live[27],
                        )
                    except AlnorModbusError as err:
                        _LOGGER.warning("Live-data read failed for UID %s: %s", uid, err)

                    try:
                        filter_result = await self.client.read_batch(
                            [("filter", uid, 41040, 5)]
                        )
                        filter_data = filter_result["filter"]
                        device.update(
                            filter_days=filter_data[0],
                            filter_period=filter_data[1],
                            filter_percent=filter_data[2],
                            exhaust_rpm=filter_data[3],
                            supply_rpm=filter_data[4],
                        )
                    except AlnorModbusError as err:
                        _LOGGER.debug("Filter-data read failed for UID %s: %s", uid, err)

                    try:
                        requested = await self.client.read_batch(
                            [("requested_mode", uid, 41500, 1)]
                        )
                        device["requested_mode"] = requested["requested_mode"][0]
                    except AlnorModbusError as err:
                        _LOGGER.debug("Requested-mode read failed for UID %s: %s", uid, err)

                    try:
                        bypass = await self.client.read_batch(
                            [("requested_bypass", uid, 41550, 1)]
                        )
                        value = bypass["requested_bypass"][0]
                        device["requested_bypass_mode"] = (
                            value if value in (0, 100, 255) else None
                        )
                    except AlnorModbusError as err:
                        device["requested_bypass_mode"] = None
                        _LOGGER.debug("Bypass-mode read failed for UID %s: %s", uid, err)

                    speed_settings = await self._async_read_speed_settings(uid)
                    if speed_settings:
                        device.update(speed_settings)
                    else:
                        previous = (
                            self.data.get("devices", {}).get(uid, {}) if self.data else {}
                        )
                        for key in (
                            "standby_supply",
                            "standby_exhaust",
                            "low_supply",
                            "low_exhaust",
                            "medium_supply",
                            "medium_exhaust",
                            "high_supply",
                            "high_exhaust",
                        ):
                            if key in previous:
                                device[key] = previous[key]

                    boost_settings = await self._async_read_boost_settings(
                        uid, rf_unique_id
                    )
                    if boost_settings:
                        device.update(boost_settings)
                    else:
                        previous = (
                            self.data.get("devices", {}).get(uid, {}) if self.data else {}
                        )
                        for key in ("boost_supply", "boost_exhaust"):
                            if key in previous:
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
