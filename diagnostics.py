"""Privacy-preserving diagnostics for Alnor entries, including failed setup."""
from __future__ import annotations
from collections.abc import Mapping
from datetime import datetime
import math
from typing import Any
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from .const import BINDING_PRODUCTS, SUPPORTED_PRODUCTS

REDACTED = "**REDACTED**"
_IDENTIFIER_FIELDS = {"host", "mac", "rf_unique_id", "rf_address", "unique_id", "serial_number"}
_IDENTITY_MAPS = {"rf_uid_map", "boost_setting_cache"}
_SAFE_TEXT = {
    "steering_read_status": {"reading", "ready", "failed"},
    "binding_model": set(BINDING_PRODUCTS),
    "model": set(SUPPORTED_PRODUCTS.values()),
    "device_type": {"vmd", "co2_sensor", "humidity_sensor", "generic", "vmi_co2_sensor", "vms_co2_sensor"},
    "exception_type": {"AlnorModbusError", "AlnorConnectionError", "AlnorProtocolError",
                       "FirmwareUpdateError", "FirmwareUpdateTimeout", "AlnorValidationError", "ValueError"},
}


def _redact_runtime_data(value: Any, key: str = "") -> Any:
    """Build a new tree; retain technical values, remove identifiers and free text.

    URLs, error messages, update history and user-assigned titles can contain
    secrets anywhere in the text. They are redacted as whole strings, not by
    guessing which URL parameters or address substrings are private.
    """
    if key in _IDENTIFIER_FIELDS:
        return REDACTED
    if isinstance(value, Mapping):
        if key in _IDENTITY_MAPS:
            return {f"device_{index}": _redact_runtime_data(item)
                    for index, item in enumerate(value.values(), 1)}
        return {field: _redact_runtime_data(item, str(field)) for field, item in value.items()
                if field != "absolute_maximum_flow"}
    if isinstance(value, (list, tuple, set)):
        return [_redact_runtime_data(item, key) for item in value]
    if isinstance(value, str):
        if value in _SAFE_TEXT.get(key, set()):
            return value
        if key in {"time", "firmware_manifest_last_checked"}:
            try:
                datetime.fromisoformat(value)
                return value
            except ValueError:
                pass
        return REDACTED
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if value is None or isinstance(value, (int, float, bool)):
        return value
    return REDACTED


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    """Return safe technical state without network access or mutation."""
    coordinator = getattr(entry, "runtime_data", None)
    return {
        "config_entry": {
            "title": REDACTED,
            "version": entry.version,
            "data": _redact_runtime_data(entry.data),
            "options": _redact_runtime_data(entry.options),
        },
        "coordinator": {
            "firmware_update": _redact_runtime_data(getattr(coordinator, "firmware_update_diagnostics", [])),
            "firmware_update_error": _redact_runtime_data(getattr(coordinator, "firmware_update_error", None)),
            "last_update_success": getattr(coordinator, "last_update_success", None),
            "update_interval_seconds": getattr(coordinator, "scan_interval", None),
            "consecutive_update_failures": getattr(coordinator, "_consecutive_update_failures", None),
            "data": _redact_runtime_data(getattr(coordinator, "data", None) or {}),
        },
    }
