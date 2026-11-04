"""Bundled UI adapter for the custom Alnor integration; no gateway transport."""
from __future__ import annotations

from pathlib import Path
from homeassistant.components.frontend import (
    add_extra_js_url, remove_extra_js_url, async_remove_panel,
)
from homeassistant.components import panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import DOMAIN, VERSION, STATIC_URL, STATIC_REGISTERED


def _remove_resources(hass: HomeAssistant, resources: dict) -> None:
    for panel in reversed(resources["panels"]):
        async_remove_panel(hass, panel)
    for url in resources["modules"]:
        remove_extra_js_url(hass, url, es5=False)


async def async_setup_frontend(hass: HomeAssistant, *, enable_extensions: bool = True) -> bool:
    """Register one UI for all gateways; roll back partially registered resources."""
    if DOMAIN in hass.data:
        return True
    if not hass.data.get(STATIC_REGISTERED):
        await hass.http.async_register_static_paths([
            StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "assets"), True)
        ])
        # HA has no static-path unregister API. Reuse on reload; routes disappear
        # on HA restart if the integration is removed. They serve assets only.
        hass.data[STATIC_REGISTERED] = True
    resources = {"panels": [], "modules": []}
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
            for name in ("alnor-device-config", "alnor-fan-controls"):
                url = f"{STATIC_URL}/{name}.js?v={VERSION}"
                add_extra_js_url(hass, url, es5=False)
                resources["modules"].append(url)
    except Exception:
        _remove_resources(hass, resources)
        raise
    hass.data[DOMAIN] = resources
    return True


async def async_unload_frontend(hass: HomeAssistant) -> bool:
    """Remove panels and resource registrations without unloading the backend."""
    resources = hass.data.pop(DOMAIN, None)
    if resources is not None:
        _remove_resources(hass, resources)
    return True
