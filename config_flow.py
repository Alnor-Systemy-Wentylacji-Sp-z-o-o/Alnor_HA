"""Config flow for the Alnor integration."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult

from .const import (
    CONFIG_ENTRY_VERSION,
    CONF_MAC,
    CONF_FIRMWARE_MANIFEST_URL,
    CONF_RECOVERY_COOLDOWN_SECONDS,
    CONF_RECOVERY_FAILURE_THRESHOLD,
    CONF_SCAN_INTERVAL,
    DEFAULT_PORT,
    DEFAULT_RECOVERY_COOLDOWN_SECONDS,
    DEFAULT_RECOVERY_FAILURE_THRESHOLD,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_RECOVERY_COOLDOWN_SECONDS,
    MAX_RECOVERY_FAILURE_THRESHOLD,
    MAX_SCAN_INTERVAL,
    MIN_RECOVERY_COOLDOWN_SECONDS,
    MIN_RECOVERY_FAILURE_THRESHOLD,
    MIN_SCAN_INTERVAL,
)
from .modbus_probe import probe_brdg
from .scanner import (
    DiscoveredGateway,
    identify_brdg_at_host,
    normalize_mac,
    scan_for_brdg,
)


def _optional_http_url(value: Any) -> str:
    """Validate an optional HTTP(S) firmware manifest URL."""
    url = str(value or "").strip()
    if not url:
        return ""
    try:
        parsed = urlparse(url)
    except ValueError as err:
        raise vol.Invalid("URL must use HTTP or HTTPS") from err
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise vol.Invalid("URL must use HTTP or HTTPS")
    return url


def _gateway_unique_id(mac: str) -> str:
    """Return a stable config-entry unique ID."""
    return f"alnor-brdg-{mac.replace(':', '')}"


class AlnorBrdgDiscoveryConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Find and configure Alnor BRDG devices on the local network."""

    VERSION = CONFIG_ENTRY_VERSION

    def __init__(self) -> None:
        self._gateways: dict[str, DiscoveredGateway] = {}
        self._discovered_gateway: DiscoveredGateway | None = None

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        """Create the options flow."""
        return AlnorOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Start with automatic discovery when the integration is added."""
        return await self.async_step_scan(user_input)

    async def async_step_scan(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Scan again and show all not-yet-configured gateways."""
        if user_input is not None:
            manual_host = str(user_input.get(CONF_HOST, "")).strip()
            if manual_host:
                return await self.async_step_manual(
                    {
                        CONF_HOST: manual_host,
                        CONF_PORT: int(user_input.get(CONF_PORT, DEFAULT_PORT)),
                    }
                )

        discovered = await scan_for_brdg(self.hass, DEFAULT_PORT)
        configured_macs = {
            normalized
            for entry in self._async_current_entries()
            if (normalized := normalize_mac(entry.data.get(CONF_MAC))) is not None
        }
        available = [item for item in discovered if item.mac not in configured_macs]
        self._gateways = {item.key: item for item in available}

        if self._gateways:
            choices = {key: item.label for key, item in self._gateways.items()}
            return self.async_show_form(
                step_id="select",
                data_schema=vol.Schema({vol.Required("gateway"): vol.In(choices)}),
            )

        if discovered:
            return self.async_abort(reason="all_devices_configured")

        return self.async_show_form(
            step_id="scan",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_HOST, default=""): str,
                    vol.Optional(CONF_PORT, default=DEFAULT_PORT): vol.All(
                        vol.Coerce(int), vol.Range(min=1, max=65535)
                    ),
                }
            ),
            errors={"base": "no_devices_found"},
        )

    async def async_step_select(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Select one gateway from the discovered list."""
        if user_input is None:
            choices = {key: item.label for key, item in self._gateways.items()}
            return self.async_show_form(
                step_id="select",
                data_schema=vol.Schema({vol.Required("gateway"): vol.In(choices)}),
            )
        gateway = self._gateways[user_input["gateway"]]
        return await self._create_entry(gateway)

    async def async_step_manual(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Configure a BRDG by host when network scanning is unavailable."""
        errors: dict[str, str] = {}
        if user_input is not None:
            host = str(user_input[CONF_HOST]).strip()
            port = int(user_input.get(CONF_PORT, DEFAULT_PORT))
            gateway = await identify_brdg_at_host(self.hass, host, port)
            if gateway is None:
                errors["base"] = "cannot_connect_or_identify"
            else:
                return await self._create_entry(gateway)

        return self.async_show_form(
            step_id="manual",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST): str,
                    vol.Required(CONF_PORT, default=DEFAULT_PORT): vol.All(
                        vol.Coerce(int), vol.Range(min=1, max=65535)
                    ),
                }
            ),
            errors=errors,
        )

    async def async_step_dhcp(self, discovery_info: Any) -> FlowResult:
        """Update an existing BRDG entry when DHCP reports a new IP address."""
        host = getattr(discovery_info, "ip", None)
        mac = normalize_mac(getattr(discovery_info, "macaddress", None))
        if not host or mac is None:
            return self.async_abort(reason="invalid_discovery")

        unique_id = _gateway_unique_id(mac)
        existing_entry = await self.async_set_unique_id(unique_id)
        if existing_entry is None:
            # Be tolerant of a legacy entry that stores the MAC but has not yet
            # migrated its config-entry unique_id.
            existing_entry = next(
                (
                    entry
                    for entry in self._async_current_entries()
                    if normalize_mac(entry.data.get(CONF_MAC)) == mac
                ),
                None,
            )
        if existing_entry is None:
            # The manifest asks DHCP only for registered devices. New-device
            # setup remains an explicit scan/manual flow until Alnor firmware
            # advertises the dedicated zeroconf service.
            return self.async_abort(reason="not_configured")

        port = int(existing_entry.data.get(CONF_PORT, DEFAULT_PORT))
        if not await probe_brdg(host, port, timeout=2.5):
            return self.async_abort(reason="cannot_connect")

        changed = (
            existing_entry.data.get(CONF_HOST) != host
            or int(existing_entry.data.get(CONF_PORT, DEFAULT_PORT)) != port
            or normalize_mac(existing_entry.data.get(CONF_MAC)) != mac
            or existing_entry.unique_id != unique_id
        )
        result = self.async_update_and_abort(
            existing_entry,
            title=f"Alnor BRDG ({host})",
            unique_id=unique_id,
            data_updates={CONF_HOST: host, CONF_PORT: port, CONF_MAC: mac},
            reason="already_configured",
        )
        if changed:
            self.hass.config_entries.async_schedule_reload(existing_entry.entry_id)
        return result

    async def async_step_zeroconf(self, discovery_info: Any) -> FlowResult:
        """Handle optional Alnor mDNS discovery when supported by BRDG firmware."""
        host = getattr(discovery_info, "host", None)
        port = int(getattr(discovery_info, "port", DEFAULT_PORT) or DEFAULT_PORT)
        if not host:
            return self.async_abort(reason="invalid_discovery")

        gateway = await identify_brdg_at_host(self.hass, str(host), port)
        if gateway is None:
            return self.async_abort(reason="cannot_connect_or_identify")

        await self.async_set_unique_id(_gateway_unique_id(gateway.mac))
        self._abort_if_unique_id_configured(
            updates={
                CONF_HOST: gateway.host,
                CONF_PORT: gateway.port,
                CONF_MAC: gateway.mac,
            }
        )
        self._discovered_gateway = gateway
        return await self.async_step_discovery_confirm()

    async def async_step_discovery_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Confirm a gateway found by zeroconf."""
        if self._discovered_gateway is None:
            return self.async_abort(reason="invalid_discovery")
        if user_input is not None:
            gateway = self._discovered_gateway
            return self.async_create_entry(
                title=f"Alnor BRDG ({gateway.host})",
                data={
                    CONF_HOST: gateway.host,
                    CONF_PORT: gateway.port,
                    CONF_MAC: gateway.mac,
                },
            )
        self._set_confirm_only()
        return self.async_show_form(
            step_id="discovery_confirm",
            description_placeholders={
                "host": self._discovered_gateway.host,
                "mac": self._discovered_gateway.mac.upper(),
            },
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Allow the user to repair or change the BRDG connection settings."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            host = str(user_input[CONF_HOST]).strip()
            port = int(user_input[CONF_PORT])
            gateway = await identify_brdg_at_host(self.hass, host, port)
            if gateway is None:
                errors["base"] = "cannot_connect_or_identify"
            else:
                await self.async_set_unique_id(_gateway_unique_id(gateway.mac))
                self._abort_if_unique_id_mismatch(reason="wrong_gateway")
                result = self.async_update_and_abort(
                    entry,
                    title=f"Alnor BRDG ({gateway.host})",
                    data_updates={
                        CONF_HOST: gateway.host,
                        CONF_PORT: gateway.port,
                        CONF_MAC: gateway.mac,
                    },
                )
                self.hass.config_entries.async_schedule_reload(entry.entry_id)
                return result

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_HOST, default=entry.data.get(CONF_HOST, "")
                    ): str,
                    vol.Required(
                        CONF_PORT, default=entry.data.get(CONF_PORT, DEFAULT_PORT)
                    ): vol.All(vol.Coerce(int), vol.Range(min=1, max=65535)),
                }
            ),
            errors=errors,
        )

    async def _create_entry(self, gateway: DiscoveredGateway) -> FlowResult:
        """Create one config entry per physical BRDG MAC address."""
        await self.async_set_unique_id(_gateway_unique_id(gateway.mac))
        self._abort_if_unique_id_configured(
            updates={
                CONF_HOST: gateway.host,
                CONF_PORT: gateway.port,
                CONF_MAC: gateway.mac,
            }
        )
        return self.async_create_entry(
            title=f"Alnor BRDG ({gateway.host})",
            data={
                CONF_HOST: gateway.host,
                CONF_PORT: gateway.port,
                CONF_MAC: gateway.mac,
            },
        )


class AlnorOptionsFlow(config_entries.OptionsFlow):
    """Configure polling and recovery behavior."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Manage integration options."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data = dict(user_input)
            try:
                data[CONF_FIRMWARE_MANIFEST_URL] = _optional_http_url(
                    data.get(CONF_FIRMWARE_MANIFEST_URL, "")
                )
            except vol.Invalid:
                errors[CONF_FIRMWARE_MANIFEST_URL] = "invalid_firmware_url"
            else:
                return self.async_create_entry(title="", data=data)

        options = self.config_entry.options if user_input is None else user_input
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SCAN_INTERVAL,
                        default=options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                    ): vol.All(
                        vol.Coerce(int),
                        vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL),
                    ),
                    vol.Required(
                        CONF_RECOVERY_FAILURE_THRESHOLD,
                        default=options.get(
                            CONF_RECOVERY_FAILURE_THRESHOLD,
                            DEFAULT_RECOVERY_FAILURE_THRESHOLD,
                        ),
                    ): vol.All(
                        vol.Coerce(int),
                        vol.Range(
                            min=MIN_RECOVERY_FAILURE_THRESHOLD,
                            max=MAX_RECOVERY_FAILURE_THRESHOLD,
                        ),
                    ),
                    vol.Required(
                        CONF_RECOVERY_COOLDOWN_SECONDS,
                        default=options.get(
                            CONF_RECOVERY_COOLDOWN_SECONDS,
                            DEFAULT_RECOVERY_COOLDOWN_SECONDS,
                        ),
                    ): vol.All(
                        vol.Coerce(int),
                        vol.Range(
                            min=MIN_RECOVERY_COOLDOWN_SECONDS,
                            max=MAX_RECOVERY_COOLDOWN_SECONDS,
                        ),
                    ),
                    vol.Optional(
                        CONF_FIRMWARE_MANIFEST_URL,
                        default=options.get(CONF_FIRMWARE_MANIFEST_URL, ""),
                    ): str,
                }
            ),
            errors=errors,
        )
