"""Set up the optional frontend once for every Alnor gateway."""
from __future__ import annotations
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResult
from .const import DOMAIN, BACKEND_DOMAIN, CONF_UI_EXTENSIONS

class AlnorFrontendConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Offer optional changes to HA device and fan dialogs explicitly."""
    VERSION = 1

    async def async_step_user(self, user_input: dict | None = None) -> FlowResult:
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if not self.hass.config_entries.async_entries(BACKEND_DOMAIN):
            return self.async_abort(reason="backend_missing")
        if user_input is not None:
            await self.async_set_unique_id(DOMAIN)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title="Alnor Frontend", data=user_input)
        return self.async_show_form(step_id="user", data_schema=vol.Schema({
            vol.Optional(CONF_UI_EXTENSIONS, default=True): bool,
        }))
