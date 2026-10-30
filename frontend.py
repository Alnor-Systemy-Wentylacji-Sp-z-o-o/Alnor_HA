"""Frontend panel registration for Alnor BRDG Discovery."""
from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url, async_register_built_in_panel
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import DOMAIN

STATIC_URL = f"/{DOMAIN}_static"
PANEL_URL = "alnor-ventilation"
PANEL_ELEMENT = "alnor-ventilation-panel"


async def async_setup_frontend(hass: HomeAssistant) -> None:
    """Serve and register the bundled Alnor ventilation panel."""
    frontend_dir = Path(__file__).parent / "frontend"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(frontend_dir), True)]
    )
    add_extra_js_url(hass, f"{STATIC_URL}/alnor-device-config.js?v=1.9.24", es5=False)
    add_extra_js_url(hass, f"{STATIC_URL}/alnor-fan-controls.js?v=1.9.39", es5=False)
    async_register_built_in_panel(
        hass=hass,
        component_name="custom",
        frontend_url_path="alnor-binding",
        show_in_sidebar=False,
        require_admin=True,
        config={"_panel_custom": {
            "name": "alnor-binding-panel",
            "module_url": f"{STATIC_URL}/alnor-binding-panel.js?v=1.9.29",
        }},
    )
    async_register_built_in_panel(
        hass=hass,
        component_name="custom",
        sidebar_title="Alnor wentylacja",
        sidebar_icon="mdi:hvac",
        frontend_url_path=PANEL_URL,
        require_admin=False,
        config={
            "_panel_custom": {
                "name": PANEL_ELEMENT,
                "module_url": f"{STATIC_URL}/alnor-ventilation-panel.js?v=1.9.35",
            }
        },
    )
