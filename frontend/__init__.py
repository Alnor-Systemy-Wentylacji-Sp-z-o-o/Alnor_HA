"""Bundled UI adapter for the custom Alnor integration; no gateway transport."""
from __future__ import annotations

import asyncio
from pathlib import Path
from homeassistant.components.frontend import (
    add_extra_js_url, remove_extra_js_url, async_remove_panel,
)
from homeassistant.components import panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import DOMAIN, VERSION, STATIC_URL, STATIC_REGISTERED

_LOCK = f"{DOMAIN}_lock"
_GENERATION = f"{DOMAIN}_generation"


def _remove_resources(hass: HomeAssistant, resources: dict) -> None:
    hass.bus.async_fire("alnor_frontend_unload")
    for panel in reversed(resources["panels"]):
        async_remove_panel(hass, panel)
    for url in resources["modules"]:
        remove_extra_js_url(hass, url, es5=False)


async def async_setup_frontend(hass: HomeAssistant, *, enable_extensions: bool = True,
                               entry_id: str | None = None) -> bool:
    """Serialize registration shared by all successfully loaded gateways."""
    async with hass.data.setdefault(_LOCK, asyncio.Lock()):
        return await _async_setup_frontend(hass, enable_extensions=enable_extensions, entry_id=entry_id)


async def _async_setup_frontend(hass: HomeAssistant, *, enable_extensions: bool,
                                entry_id: str | None) -> bool:
    """Register one UI for all gateways; roll back partially registered resources."""
    if DOMAIN in hass.data:
        if entry_id is not None:
            hass.data[DOMAIN]["entries"].add(entry_id)
        return True
    if not hass.data.get(STATIC_REGISTERED):
        await hass.http.async_register_static_paths([
            StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "assets"), True)
        ])
        # HA has no static-path unregister API. Reuse on reload; routes disappear
        # on HA restart if the integration is removed. They serve assets only.
        hass.data[STATIC_REGISTERED] = True
    generation = hass.data[_GENERATION] = hass.data.get(_GENERATION, 0) + 1
    resources = {"panels": [], "modules": [], "entries": {entry_id} if entry_id else set()}
    try:
        for path, element, title, icon, admin in (
            ("alnor-binding", "alnor-binding-panel", None, None, True),
            ("alnor-ventilation", "alnor-ventilation-panel", "Alnor wentylacja", "mdi:hvac", False),
        ):
            await panel_custom.async_register_panel(
                hass=hass, frontend_url_path=path, webcomponent_name=element,
                sidebar_title=title, sidebar_icon=icon, require_admin=admin,
                module_url=f"{STATIC_URL}/{element}.js?v={VERSION}",
            )
            resources["panels"].append(path)
        if enable_extensions:
            for name in ("alnor-frontend-lifecycle", "alnor-device-config", "alnor-fan-controls"):
                # ES modules execute once per URL. A new generation lets the
                # same tab reinstall extensions after a last-entry reload.
                url = f"{STATIC_URL}/{name}.js?v={VERSION}&generation={generation}"
                add_extra_js_url(hass, url, es5=False)
                resources["modules"].append(url)
    except Exception:
        _remove_resources(hass, resources)
        raise
    hass.data[DOMAIN] = resources
    return True


async def async_unload_frontend(hass: HomeAssistant, *, entry_id: str | None = None) -> bool:
    """Remove shared resources only after the last gateway unloads."""
    async with hass.data.setdefault(_LOCK, asyncio.Lock()):
        resources = hass.data.get(DOMAIN)
        if resources is None:
            return True
        if entry_id is not None:
            resources["entries"].discard(entry_id)
            if resources["entries"]:
                return True
        hass.data.pop(DOMAIN)
        _remove_resources(hass, resources)
    return True
