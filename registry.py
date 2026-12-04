"""Config-entry-scoped registry lookups with compatibility for older HA."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntry, DeviceRegistry


def get_entry_device(registry: DeviceRegistry, entry_id: str,
                     identifier: tuple[str, str]) -> DeviceEntry | None:
    """Use the scoped API where identifiers are unique only within an entry."""
    if lookup := getattr(registry, "async_get_device_by_identifier", None):
        return lookup(identifier, entry_id)
    return registry.async_get_device(identifiers={identifier})
