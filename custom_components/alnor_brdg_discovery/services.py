"""Integration-wide entity action registration; independent of loaded gateways."""
from __future__ import annotations
import asyncio
import math
from typing import Any
import voluptuous as vol
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.service import (
    async_register_platform_entity_service, async_register_batched_platform_entity_service,
)
from .const import DOMAIN


def _duration(value: Any) -> int:
    """Accept integral numeric input without truncation or boolean coercion."""
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as err:
        raise vol.Invalid("Duration must be an integer between 1 and 1080") from err
    if isinstance(value, bool) or not math.isfinite(number) or not number.is_integer() or not 1 <= number <= 1080:
        raise vol.Invalid("Duration must be an integer between 1 and 1080")
    return int(number)


async def _async_set_timed_speed(entities: list[Any], call: ServiceCall) -> None:
    """Select mode entities from device/area targets, rejecting explicit wrong targets."""
    supported = [entity for entity in entities if callable(getattr(entity, "async_set_timed_speed", None))]
    requested = call.data.get("entity_id", [])
    if isinstance(requested, str):
        requested = [] if requested == "all" else [requested]
    unsupported = {entity.entity_id for entity in entities if entity not in supported}
    if not supported or unsupported.intersection(requested):
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unsupported_action_target")
    await asyncio.gather(*(entity.async_set_timed_speed(mode=call.data["mode"], duration=call.data["duration"])
                           for entity in supported))


@callback
def async_register_actions(hass: HomeAssistant) -> None:
    """Register once in async_setup, including when no config entry is loaded."""
    async_register_platform_entity_service(
        hass, DOMAIN, "set_operating_mode", entity_domain="fan",
        schema={vol.Required("mode"): vol.In(["off", "away", "low", "medium", "high", "auto", "boost"])},
        func="async_set_operating_mode",
    )
    timed_schema = {vol.Required("mode"): vol.In(["low", "medium", "high"]),
                    vol.Required("duration"): _duration}
    async_register_platform_entity_service(
        hass, DOMAIN, "set_timed_mode", entity_domain="fan",
        schema=timed_schema, func="async_set_timed_mode",
    )
    async_register_batched_platform_entity_service(
        hass, DOMAIN, "set_timed_speed", entity_domain="select",
        schema=timed_schema, func=_async_set_timed_speed,
    )
