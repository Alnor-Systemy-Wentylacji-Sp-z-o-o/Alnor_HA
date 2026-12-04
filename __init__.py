"""Alnor BRDG Discovery integration."""
from __future__ import annotations

import asyncio
import logging
import re

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers import config_validation as cv

from .const import (
    CONF_IGNORED_RF_DEVICES,
    CONF_MAC,
    CONF_REGISTRY_CLEANUP_VERSION,
    CONF_RF_UID_MAP,
    CONFIG_ENTRY_VERSION,
    DEFAULT_PORT,
    DOMAIN,
    PLATFORMS,
    REGISTRY_CLEANUP_VERSION,
)
from .coordinator import AlnorCoordinator
from .services import async_register_actions
from .registry import get_entry_device
from .frontend import async_setup_frontend, async_unload_frontend
from .scanner import (
    DiscoveredGateway,
    find_brdg_by_mac,
    normalize_mac,
    scan_for_brdg,
)

_LOGGER = logging.getLogger(__name__)
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register actions independently of the state of config entries."""
    async_register_actions(hass)
    return True


async def _async_find_gateway_for_entry(
    hass: HomeAssistant, entry: ConfigEntry
) -> DiscoveredGateway | None:
    """Find the physical BRDG belonging to a config entry."""
    port = int(entry.data.get(CONF_PORT, DEFAULT_PORT))
    old_host = entry.data.get(CONF_HOST)
    stored_mac = normalize_mac(entry.data.get(CONF_MAC))
    if stored_mac:
        return await find_brdg_by_mac(
            hass,
            stored_mac,
            port,
            preferred_host=old_host,
        )

    # Legacy entries have only an IP address. Scan once, verify the BRDG product
    # registers and then persist the resolved physical MAC.
    gateways = await scan_for_brdg(hass, port)
    return next((item for item in gateways if item.host == old_host), None)


async def _async_apply_gateway_identity(
    hass: HomeAssistant, entry: ConfigEntry, gateway: DiscoveredGateway
) -> None:
    """Persist MAC identity and the gateway's current DHCP address."""
    old_host = entry.data.get(CONF_HOST)
    new_data = dict(entry.data)
    new_data.update(
        {
            CONF_HOST: gateway.host,
            CONF_PORT: gateway.port,
            CONF_MAC: gateway.mac,
        }
    )
    hass.config_entries.async_update_entry(
        entry,
        data=new_data,
        unique_id=f"alnor-brdg-{gateway.key}",
        title=f"Alnor BRDG ({gateway.host})",
    )
    if old_host != gateway.host:
        _LOGGER.info(
            "Updated Alnor BRDG %s address from %s to %s",
            gateway.mac,
            old_host,
            gateway.host,
        )


def _remove_registry_device(
    hass: HomeAssistant, device_registry: dr.DeviceRegistry, device: dr.DeviceEntry
) -> None:
    """Remove a device and all entity-registry rows attached to it."""
    entity_registry = er.async_get(hass)
    for entity in list(er.async_entries_for_device(entity_registry, device.id)):
        entity_registry.async_remove(entity.entity_id)
    device_registry.async_remove_device(device.id)


def _remove_legacy_uid_devices(
    hass: HomeAssistant, entry: ConfigEntry, old_uid: int
) -> None:
    """Remove old UID-based registry objects after one RF device changes UID."""
    device_registry = dr.async_get(hass)
    suffix = f"_uid_{old_uid}"
    for device in list(
        dr.async_entries_for_config_entry(device_registry, entry.entry_id)
    ):
        domain_identifiers = {
            value for domain, value in device.identifiers if domain == DOMAIN
        }
        if any(value.endswith(suffix) for value in domain_identifiers):
            _LOGGER.info(
                "Removing stale UID-based Alnor device %s after UID %s changed",
                device.name_by_user or device.name,
                old_uid,
            )
            _remove_registry_device(hass, device_registry, device)


def _current_rf_uid_map(
    entry: ConfigEntry, coordinator: AlnorCoordinator
) -> dict[str, int]:
    """Build a stable RF-to-UID map while tolerating transient identity errors."""
    devices = coordinator.data.get("devices", {})
    current_map = {
        str(device["rf_unique_id"]): int(uid)
        for uid, device in devices.items()
        if device.get("rf_unique_id")
    }

    previous_map = {
        str(rf_id): int(uid)
        for rf_id, uid in entry.data.get(CONF_RF_UID_MAP, {}).items()
    }
    bound_uids = {
        int(uid) for uid in coordinator.data.get("hub", {}).get("uids", [])
    }

    # If one identity read failed temporarily, keep the previous identity for
    # that still-bound UID. This prevents a brief RF timeout from looking like a
    # remove/add operation and triggering an unnecessary integration reload.
    for rf_id, uid in previous_map.items():
        if rf_id in current_map or uid not in bound_uids:
            continue
        device = devices.get(uid, {})
        if device.get("communication_error"):
            current_map[rf_id] = uid

    return current_map


async def _async_sync_rf_uid_registry(
    hass: HomeAssistant, entry: ConfigEntry, coordinator: AlnorCoordinator
) -> bool:
    """Persist RF-address-to-UID mapping and purge stale UID registry objects.

    Returns True when the platform set must be reloaded because a physical RF
    device was added, removed or moved to a different UID.
    """
    current_map = _current_rf_uid_map(entry, coordinator)
    previous_map = {
        str(rf_id): int(uid)
        for rf_id, uid in entry.data.get(CONF_RF_UID_MAP, {}).items()
    }

    for rf_id, new_uid in current_map.items():
        old_uid = previous_map.get(rf_id)
        if old_uid is not None and old_uid != new_uid:
            _LOGGER.info(
                "RF device %s moved from UID %s to UID %s; removing stale UID device",
                rf_id,
                old_uid,
                new_uid,
            )
            _remove_legacy_uid_devices(hass, entry, old_uid)

    # The BRDG identity snapshot is authoritative. Once an RF identity
    # disappears from a successful snapshot, remove the stale device and all
    # entity-registry rows automatically.
    device_registry = dr.async_get(hass)
    for stale_rf_id, old_uid in previous_map.items():
        # _current_rf_uid_map() already preserves the previous RF identity when
        # a still-bound UID has a transient communication failure. Therefore,
        # if an RF identity is absent here, a successful snapshot either
        # removed it or replaced it with another physical device at the same
        # UID, and its stale registry row can be removed safely.
        if stale_rf_id in current_map:
            continue
        stale_device = get_entry_device(device_registry, entry.entry_id,
                                        (DOMAIN, f"rf_{stale_rf_id}"))
        if stale_device is not None:
            _LOGGER.info(
                "Removing unbound Alnor RF device %s previously assigned to UID %s",
                stale_rf_id,
                old_uid,
            )
            _remove_registry_device(hass, device_registry, stale_device)

    if current_map == previous_map:
        return False

    new_data = dict(entry.data)
    new_data[CONF_RF_UID_MAP] = current_map
    hass.config_entries.async_update_entry(entry, data=new_data)
    return True


async def _async_cleanup_legacy_registry_devices(
    hass: HomeAssistant, entry: ConfigEntry, coordinator: AlnorCoordinator
) -> None:
    """One-time cleanup of duplicate IP/UID devices from pre-MAC releases."""
    if (
        int(entry.data.get(CONF_REGISTRY_CLEANUP_VERSION, 0))
        >= REGISTRY_CLEANUP_VERSION
    ):
        return

    active_identifiers: set[tuple[str, str]] = {
        (DOMAIN, f"brdg_{coordinator.gateway_identity}")
    }
    active_identifiers.update(
        (DOMAIN, f"rf_{device['rf_unique_id']}")
        for device in coordinator.data.get("devices", {}).values()
        if device.get("rf_unique_id")
    )

    legacy_hub_pattern = re.compile(r"^brdg_(?:\d{1,3}\.){3}\d{1,3}$")
    device_registry = dr.async_get(hass)
    for device in list(
        dr.async_entries_for_config_entry(device_registry, entry.entry_id)
    ):
        if device.identifiers & active_identifiers:
            continue
        domain_values = {
            value for domain, value in device.identifiers if domain == DOMAIN
        }
        legacy_hub = any(
            legacy_hub_pattern.fullmatch(value) for value in domain_values
        )
        legacy_uid_matches = [
            match
            for value in domain_values
            if (match := re.search(r"_uid_(\d+)$", value)) is not None
        ]
        if not legacy_hub and not legacy_uid_matches:
            continue

        if legacy_uid_matches and not legacy_hub:
            legacy_uids = {int(match.group(1)) for match in legacy_uid_matches}
            current_rf_uids = {
                int(uid)
                for uid, rf_device in coordinator.data.get("devices", {}).items()
                if rf_device.get("rf_unique_id")
            }
            stored_rf_uids = {
                int(uid) for uid in entry.data.get(CONF_RF_UID_MAP, {}).values()
            }
            # Only remove a UID-based row automatically when there is a known
            # RF-identified successor. Truly orphaned historical rows remain
            # removable from the three-dot menu instead of being guessed away.
            if not legacy_uids & (current_rf_uids | stored_rf_uids):
                continue
        _LOGGER.info(
            "Removing legacy Alnor registry duplicate %s (%s)",
            device.name_by_user or device.name,
            sorted(domain_values),
        )
        _remove_registry_device(hass, device_registry, device)

    new_data = dict(entry.data)
    new_data[CONF_REGISTRY_CLEANUP_VERSION] = REGISTRY_CLEANUP_VERSION
    hass.config_entries.async_update_entry(entry, data=new_data)


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Migrate older Alnor BRDG config entries to the current schema."""
    if entry.version > CONFIG_ENTRY_VERSION:
        _LOGGER.error(
            "Cannot migrate Alnor config entry from unsupported version %s",
            entry.version,
        )
        return False

    # Versions 1 and 2 stored the gateway mainly by IP address. Version 3
    # introduced persistent MAC/RF identity. Version 4 adds quality options and
    # Repairs support without changing existing connection data.
    if entry.version < CONFIG_ENTRY_VERSION:
        old_version = entry.version
        hass.config_entries.async_update_entry(entry, version=CONFIG_ENTRY_VERSION)
        _LOGGER.info(
            "Migrated Alnor config entry %s from version %s to version %s",
            entry.entry_id,
            old_version,
            CONFIG_ENTRY_VERSION,
        )

    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up an Alnor BRDG config entry."""
    if not entry.data.get(CONF_MAC):
        gateway = await _async_find_gateway_for_entry(hass, entry)
        if gateway is None:
            raise ConfigEntryNotReady(
                "Could not resolve MAC for legacy Alnor BRDG entry"
            )
        await _async_apply_gateway_identity(hass, entry, gateway)

    coordinator = AlnorCoordinator(hass, entry)
    try:
        await coordinator.async_config_entry_first_refresh()
    except ConfigEntryNotReady as first_error:
        # Setup-time recovery is immediate; runtime recovery is thresholded and
        # rate-limited inside the coordinator.
        if not await coordinator.async_recover_gateway(force=True):
            raise first_error
        await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator

    async def _async_entry_updated(
        hass: HomeAssistant, updated_entry: ConfigEntry
    ) -> None:
        """Apply options changed from UI or binding helper entities."""
        runtime_coordinator: AlnorCoordinator | None = getattr(
            updated_entry, "runtime_data", None
        )
        if runtime_coordinator is not None:
            runtime_coordinator.async_apply_entry_options()

    entry.async_on_unload(entry.add_update_listener(_async_entry_updated))

    await _async_sync_rf_uid_registry(hass, entry, coordinator)
    await _async_cleanup_legacy_registry_devices(hass, entry, coordinator)

    device_registry = dr.async_get(hass)
    for device in list(
        dr.async_entries_for_config_entry(device_registry, entry.entry_id)
    ):
        if device.model == "ZONING-BOARD":
            _remove_registry_device(hass, device_registry, device)

    entity_registry = er.async_get(hass)
    # Remove experimental unbind buttons left in the registry by the test build.
    for entity in list(
        er.async_entries_for_config_entry(entity_registry, entry.entry_id)
    ):
        if (
            entity.domain == "button"
            and entity.platform == DOMAIN
            and entity.unique_id.endswith(
                ("_test_unbind_method_a", "_test_unbind_method_b")
            )
        ):
            entity_registry.async_remove(entity.entity_id)

    obsolete_ids = {
        f"{coordinator.host}_hub_binding_uid",
        f"{coordinator.gateway_identity}_hub_binding_uid",
    }
    for obsolete_unique_id in obsolete_ids:
        obsolete_entity_id = entity_registry.async_get_entity_id(
            "number", DOMAIN, obsolete_unique_id
        )
        if obsolete_entity_id:
            entity_registry.async_remove(obsolete_entity_id)

    # Older builds created three VMD binary sensors whose registers are not
    # exposed by the verified VMD map. Remove those permanently-unknown rows.
    for device in coordinator.data.get("devices", {}).values():
        if device.get("device_type") != "vmd" or not device.get("rf_unique_id"):
            continue
        for key in ("outdoor_humidity", "secondary_heater_demand"):
            obsolete_entity_id = entity_registry.async_get_entity_id(
                "sensor", DOMAIN, f"rf_{device['rf_unique_id']}_{key}"
            )
            if obsolete_entity_id:
                entity_registry.async_remove(obsolete_entity_id)
        for key in ("supply_rpm", "exhaust_rpm"):
            rpm_id = entity_registry.async_get_entity_id(
                "sensor", DOMAIN, f"rf_{device['rf_unique_id']}_{key}"
            )
            rpm_entry = entity_registry.async_get(rpm_id) if rpm_id else None
            # Enable the old integration-default-disabled measurements, while
            # preserving an explicit user decision to disable them.
            if rpm_entry and rpm_entry.disabled_by == er.RegistryEntryDisabler.INTEGRATION:
                entity_registry.async_update_entity(rpm_id, disabled_by=None)
        steering_id = entity_registry.async_get_entity_id(
            "sensor", DOMAIN, f"rf_{device['rf_unique_id']}_fan_steering_method"
        )
        steering_entry = entity_registry.async_get(steering_id) if steering_id else None
        if steering_entry:
            changes = {}
            if steering_entry.disabled_by is None:
                changes["disabled_by"] = er.RegistryEntryDisabler.INTEGRATION
            if steering_entry.hidden_by is None:
                changes["hidden_by"] = er.RegistryEntryHider.INTEGRATION
            if changes:
                entity_registry.async_update_entity(steering_id, **changes)
        for key in ("rf_status", "fault_status", "value_error_status"):
            obsolete_entity_id = entity_registry.async_get_entity_id(
                "binary_sensor",
                DOMAIN,
                f"rf_{device['rf_unique_id']}_{key}",
            )
            if obsolete_entity_id:
                entity_registry.async_remove(obsolete_entity_id)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    def _platform_signature() -> set[tuple[str, int, str]]:
        """Return RF devices for which platforms can currently create entities."""
        return {
            (
                str(device["rf_unique_id"]),
                int(uid),
                str(device.get("device_type", "generic")),
            )
            for uid, device in coordinator.data.get("devices", {}).items()
            if device.get("supported") and device.get("rf_unique_id")
        }

    loaded_platform_signature = _platform_signature()
    sync_task: asyncio.Task[None] | None = None
    reload_scheduled = False

    async def _sync_devices_after_update() -> None:
        """Synchronize RF identities and reload once when platform set changes."""
        nonlocal reload_scheduled
        identity_changed = await _async_sync_rf_uid_registry(hass, entry, coordinator)
        newly_available = _platform_signature() - loaded_platform_signature
        if (identity_changed or newly_available) and not reload_scheduled:
            reload_scheduled = True
            _LOGGER.info(
                "RF device set changed for BRDG %s; reloading Alnor platforms",
                coordinator.mac,
            )
            hass.async_create_task(
                hass.config_entries.async_reload(entry.entry_id),
                f"Reload Alnor RF platforms {coordinator.gateway_identity}",
            )

    def _handle_coordinator_update() -> None:
        nonlocal sync_task
        if not coordinator.last_update_success:
            return
        if sync_task is not None and not sync_task.done():
            return
        sync_task = entry.async_create_background_task(
            hass,
            _sync_devices_after_update(),
            f"Alnor RF identity sync {coordinator.gateway_identity}",
        )

    entry.async_on_unload(coordinator.async_add_listener(_handle_coordinator_update))

    async def _delayed_initial_refresh() -> None:
        """Refresh configuration registers after the RF node settles."""
        for delay in (2, 5):
            await asyncio.sleep(delay)
            await coordinator.async_request_refresh()

    entry.async_create_background_task(
        hass,
        _delayed_initial_refresh(),
        f"Alnor BRDG delayed initial refresh {coordinator.gateway_identity}",
    )
    try:
        await async_setup_frontend(hass, entry_id=entry.entry_id)
    except Exception:
        await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
        await coordinator.async_shutdown()
        raise
    return True


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: ConfigEntry, device_entry: dr.DeviceEntry
) -> bool:
    """Remember RF child removals without changing the physical BRDG binding."""
    domain_values = {
        value for domain, value in device_entry.identifiers if domain == DOMAIN
    }

    is_hub = any(value.startswith("brdg_") for value in domain_values)
    if is_hub:
        _LOGGER.warning(
            "Refusing direct removal of active Alnor BRDG hub %s; remove the config entry instead",
            device_entry.name_by_user or device_entry.name,
        )
        return False

    rf_ids = {
        match.group(1).lower()
        for value in domain_values
        if (match := re.fullmatch(r"rf_([0-9a-fA-F]{8})", value))
    }
    # Resolve legacy UID-based registry rows to RF identities when possible.
    legacy_uids = {
        int(match.group(1))
        for value in domain_values
        if (match := re.search(r"_uid_(\d+)$", value))
    }
    previous_map = entry.data.get(CONF_RF_UID_MAP, {})
    rf_ids.update(
        str(rf_id) for rf_id, uid in previous_map.items() if int(uid) in legacy_uids
    )
    coordinator: AlnorCoordinator | None = getattr(entry, "runtime_data", None)
    if coordinator is not None and coordinator.data:
        rf_ids.update(
            str(device["rf_unique_id"])
            for uid, device in coordinator.data.get("devices", {}).items()
            if int(uid) in legacy_uids and device.get("rf_unique_id")
        )

    if rf_ids:
        new_data = dict(entry.data)
        ignored = set(new_data.get(CONF_IGNORED_RF_DEVICES, [])) | rf_ids
        new_data[CONF_IGNORED_RF_DEVICES] = sorted(ignored)
        new_data[CONF_RF_UID_MAP] = {
            rf_id: uid for rf_id, uid in previous_map.items() if rf_id not in ignored
        }
        hass.config_entries.async_update_entry(entry, data=new_data)
        # Prevent a concurrent identity sync from reloading this removed device.
        # Keep hub UIDs occupied: the physical BRDG bindings still exist.
        if coordinator is not None and coordinator.data:
            devices = coordinator.data.get("devices", {})
            for uid, device in list(devices.items()):
                if device.get("rf_unique_id") in ignored or int(uid) in legacy_uids:
                    devices.pop(uid)

    _LOGGER.info(
        "Allowing Home Assistant registry removal of Alnor child device %s with identifiers %s",
        device_entry.name_by_user or device_entry.name,
        device_entry.identifiers,
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry and stop integration-owned tasks."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        coordinator: AlnorCoordinator | None = getattr(entry, "runtime_data", None)
        try:
            if coordinator is not None:
                await coordinator.async_shutdown()
        finally:
            await async_unload_frontend(hass, entry_id=entry.entry_id)
    return unload_ok
