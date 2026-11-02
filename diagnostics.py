"""Diagnostics support for the Alnor integration."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_IGNORED_RF_DEVICES, CONF_MAC, CONF_RF_UID_MAP
from .coordinator import AlnorCoordinator

REDACTED = "**REDACTED**"


def _redact_runtime_data(data: dict[str, Any]) -> dict[str, Any]:
    """Return a diagnostics-safe copy of coordinator data."""
    result = deepcopy(data)
    hub = result.get("hub", {})
    if "host" in hub:
        hub["host"] = REDACTED
    if "mac" in hub:
        hub["mac"] = REDACTED

    devices = result.get("devices", {})
    for device in devices.values():
        if "rf_unique_id" in device:
            device["rf_unique_id"] = REDACTED
        if "rf_address" in device:
            device["rf_address"] = REDACTED
    return result


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for one Alnor config entry."""
    coordinator: AlnorCoordinator = entry.runtime_data
    entry_data = dict(entry.data)
    if CONF_MAC in entry_data:
        entry_data[CONF_MAC] = REDACTED
    if CONF_RF_UID_MAP in entry_data:
        entry_data[CONF_RF_UID_MAP] = {
            REDACTED: uid for uid in entry_data[CONF_RF_UID_MAP].values()
        }
    if CONF_IGNORED_RF_DEVICES in entry_data:
        entry_data[CONF_IGNORED_RF_DEVICES] = [
            REDACTED for _ in entry_data[CONF_IGNORED_RF_DEVICES]
        ]
    if "host" in entry_data:
        entry_data["host"] = REDACTED

    return {
        "config_entry": {
            "title": entry.title,
            "version": entry.version,
            "data": entry_data,
            "options": dict(entry.options),
        },
        "coordinator": {
            "firmware_update": deepcopy(getattr(coordinator, "firmware_update_diagnostics", [])),
            "last_update_success": coordinator.last_update_success,
            "update_interval_seconds": coordinator.scan_interval,
            "consecutive_update_failures": coordinator._consecutive_update_failures,
            "data": _redact_runtime_data(coordinator.data or {}),
        },
    }
