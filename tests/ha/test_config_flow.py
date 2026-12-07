"""Exercise the complete config flow through HA's real FlowManager."""
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.alnor_brdg_discovery.const import (
    CONFIG_ENTRY_VERSION, DOMAIN, DEFAULT_PORT, DEFAULT_SCAN_INTERVAL,
    DEFAULT_RECOVERY_FAILURE_THRESHOLD, DEFAULT_RECOVERY_COOLDOWN_SECONDS,
)
from custom_components.alnor_brdg_discovery.scanner import DiscoveredGateway
from custom_components.alnor_brdg_discovery.config_flow import AlnorBrdgDiscoveryConfigFlow

pytestmark = pytest.mark.usefixtures("discovery_io", "mock_setup_entry")


async def start(hass, source=config_entries.SOURCE_USER, **context):
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": source, **context})


async def test_scan_select_creates_entry(hass, gateway, mock_setup_entry):
    result = await start(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "select"
    assert result["data_schema"]({"gateway": gateway.key}) == {"gateway": gateway.key}
    with pytest.raises(vol.Invalid):
        result["data_schema"]({"gateway": "unknown"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"gateway": gateway.key})
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"host": gateway.host, "port": 502, "mac": gateway.mac}
    assert result["result"].unique_id == f"alnor-brdg-{gateway.key}"
    assert result["result"].version == CONFIG_ENTRY_VERSION
    mock_setup_entry.assert_awaited_once()


async def test_scan_no_devices_manual_retry(hass, gateway, discovery_io):
    scan, identify, _ = discovery_io
    scan.return_value = []
    result = await start(hass)
    assert result["step_id"] == "scan"
    assert result["errors"] == {"base": "no_devices_found"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["step_id"] == "scan"
    assert scan.await_count == 2
    identify.return_value = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": gateway.host, "port": 1502})
    assert result["step_id"] == "manual"
    assert result["errors"] == {"base": "cannot_connect_or_identify"}
    identify.return_value = DiscoveredGateway(gateway.host, 1502, gateway.mac)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": f" {gateway.host} ", "port": 1502})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["port"] == 1502
    identify.assert_awaited_with(hass, gateway.host, 1502)


async def test_all_detected_gateways_already_configured(hass, entry):
    entry.add_to_hass(hass)
    result = await start(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "all_devices_configured"


async def test_scan_filters_configured_keeps_other_gateway(hass, entry, discovery_io, gateway):
    entry.add_to_hass(hass)
    other = DiscoveredGateway("192.0.2.11", 502, "58:f3:87:78:17:84")
    discovery_io[0].return_value = [gateway, other]
    result = await start(hass)
    with pytest.raises(vol.Invalid):
        result["data_schema"]({"gateway": gateway.key})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"gateway": other.key})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert len(hass.config_entries.async_entries(DOMAIN)) == 2


async def test_manual_duplicate_updates_address(hass, gateway, entry, discovery_io):
    entry.add_to_hass(hass)
    discovery_io[0].return_value = []
    moved = DiscoveredGateway("192.0.2.99", 1502, gateway.mac)
    discovery_io[1].return_value = moved
    result = await start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": moved.host, "port": moved.port})
    assert result["reason"] == "already_configured"
    assert entry.data["host"] == moved.host
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


@pytest.mark.parametrize("info,reason", [
    (SimpleNamespace(), "invalid_discovery"),
    (SimpleNamespace(ip="192.0.2.10", macaddress="bad"), "invalid_discovery"),
    (SimpleNamespace(ip="192.0.2.10", macaddress="58f387781783"), "not_configured"),
])
async def test_dhcp_rejects_invalid_or_unregistered(hass, info, reason):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_DHCP}, data=info)
    assert result["reason"] == reason


@pytest.mark.parametrize("legacy,changed,reachable", [(False, False, True), (False, True, True), (True, True, True), (False, True, False)])
async def test_dhcp_existing_gateway(hass, entry, gateway, discovery_io, legacy, changed, reachable):
    if legacy:
        entry = MockConfigEntry(domain=DOMAIN, version=CONFIG_ENTRY_VERSION, data=dict(entry.data))
    entry.add_to_hass(hass)
    host = "192.0.2.99" if changed else gateway.host
    discovery_io[2].return_value = reachable
    with patch.object(hass.config_entries, "async_schedule_reload") as reload:
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_DHCP}, data=SimpleNamespace(ip=host, macaddress=gateway.key))
    assert result["reason"] == ("already_configured" if reachable else "cannot_connect")
    assert reload.call_count == int(changed and reachable)
    assert entry.data["host"] == (host if reachable else gateway.host)


@pytest.mark.parametrize("valid,reachable", [(False, True), (True, False), (True, True)])
async def test_zeroconf_discovery_and_confirmation(hass, gateway, discovery_io, valid, reachable):
    discovery_io[1].return_value = gateway if reachable else None
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=SimpleNamespace(host=gateway.host if valid else None, port=DEFAULT_PORT))
    if not valid or not reachable:
        assert result["reason"] == ("invalid_discovery" if not valid else "cannot_connect_or_identify")
        return
    assert result["step_id"] == "discovery_confirm"
    assert result["description_placeholders"]["host"] == gateway.host
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_zeroconf_duplicate(hass, gateway, entry):
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=SimpleNamespace(host=gateway.host, port=502))
    assert result["reason"] == "already_configured"


@pytest.mark.parametrize("outcome", ["failure", "wrong_gateway", "success"])
async def test_reconfigure(hass, entry, gateway, discovery_io, outcome):
    entry.add_to_hass(hass)
    result = await start(hass, config_entries.SOURCE_RECONFIGURE, entry_id=entry.entry_id)
    assert result["step_id"] == "reconfigure"
    assert result["data_schema"]({"host": gateway.host, "port": 502})["host"] == gateway.host
    moved = DiscoveredGateway("192.0.2.99", 1502, gateway.mac if outcome != "wrong_gateway" else "58:f3:87:78:17:84")
    discovery_io[1].return_value = None if outcome == "failure" else moved
    with patch.object(hass.config_entries, "async_schedule_reload") as reload:
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": moved.host, "port": moved.port})
    if outcome == "failure":
        assert result["errors"] == {"base": "cannot_connect_or_identify"}
    else:
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == ("wrong_gateway" if outcome == "wrong_gateway" else "reconfigure_successful")
    assert reload.call_count == int(outcome == "success")
    assert entry.data["host"] == (moved.host if outcome == "success" else gateway.host)


async def test_options_form_validation_and_save(hass, entry):
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    defaults = result["data_schema"]({})
    assert defaults["scan_interval"] == DEFAULT_SCAN_INTERVAL
    assert defaults["recovery_failure_threshold"] == DEFAULT_RECOVERY_FAILURE_THRESHOLD
    assert defaults["recovery_cooldown_seconds"] == DEFAULT_RECOVERY_COOLDOWN_SECONDS
    values = {**defaults, "firmware_manifest_url": "ftp://example.invalid/fw.json"}
    result = await hass.config_entries.options.async_configure(result["flow_id"], values)
    assert result["errors"] == {"firmware_manifest_url": "invalid_firmware_url"}
    values.update(scan_interval=45, firmware_manifest_url=" https://example.invalid/fw.json ")
    result = await hass.config_entries.options.async_configure(result["flow_id"], values)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["scan_interval"] == 45
    assert entry.options["firmware_manifest_url"] == "https://example.invalid/fw.json"


@pytest.mark.parametrize("url,valid", [("", True), ("http://[", False)])
async def test_options_empty_and_malformed_url(hass, entry, url, valid):
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    values = result["data_schema"]({})
    values["firmware_manifest_url"] = url
    result = await hass.config_entries.options.async_configure(result["flow_id"], values)
    if valid:
        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert entry.options["firmware_manifest_url"] == ""
    else:
        assert result["errors"] == {"firmware_manifest_url": "invalid_firmware_url"}


async def test_step_forms_and_missing_discovery_state(hass, gateway):
    # Guard/form-only paths are not entered by FlowManager's normal transitions.
    # Use the actual flow class/HA methods, without AST extraction or API doubles.
    flow = AlnorBrdgDiscoveryConfigFlow()
    flow.hass = hass
    flow._gateways = {gateway.key: gateway}
    result = await flow.async_step_select()
    assert result["step_id"] == "select"
    result = await flow.async_step_manual()
    assert result["step_id"] == "manual"
    for port in (0, 65536):
        with pytest.raises(vol.Invalid):
            result["data_schema"]({"host": gateway.host, "port": port})
    result = await flow.async_step_discovery_confirm()
    assert result["reason"] == "invalid_discovery"


async def test_discovery_cannot_create_two_flows_for_same_gateway(hass, gateway):
    info = SimpleNamespace(host=gateway.host, port=502)
    first = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=info)
    assert first["step_id"] == "discovery_confirm"
    second = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=info)
    assert second["type"] is FlowResultType.ABORT
    assert second["reason"] == "already_in_progress"
