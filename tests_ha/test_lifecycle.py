"""Real HA setup, platforms, runtime data, registries, reload and removal."""
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState
from homeassistant.components.frontend import DATA_PANELS, DATA_EXTRA_MODULE_URL
from homeassistant.helpers import device_registry as dr, entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.alnor_brdg_discovery.const import CONFIG_ENTRY_VERSION, DOMAIN, PRODUCT_VMI_02MC02
from custom_components.alnor_brdg_discovery.modbus_client import AlnorModbusError
from custom_components.alnor_brdg_discovery.registry import get_entry_device
from custom_components.alnor_brdg_discovery.scanner import DiscoveredGateway

pytestmark = pytest.mark.usefixtures("gateway_io")


def rows(hass, entry):
    return er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)


def devices(hass, entry):
    return dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)


def modules(hass):
    return {url for url in hass.data[DATA_EXTRA_MODULE_URL].urls if url.startswith("/alnor_frontend_static/")}


async def setup(hass, entry):
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED


async def test_flow_creation_loads_real_platforms(hass, discovery_io, gateway, gateway_io):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"gateway": gateway.key})
    await hass.async_block_till_done()
    entry = result["result"]
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data.host == gateway.host
    assert gateway_io.read.await_count >= 1
    assert len(devices(hass, entry)) == 1
    assert len(rows(hass, entry)) == 9
    assert all(hass.states.get(row.entity_id) is not None for row in rows(hass, entry))
    assert devices(hass, entry)[0].sw_version == "53"
    assert {"alnor-binding", "alnor-ventilation"} <= hass.data[DATA_PANELS].keys()
    assert len(modules(hass)) == 3
    assert hass.services.has_service(DOMAIN, "set_timed_speed")


async def test_reload_preserves_entity_and_device_identity(hass, entry, gateway_io):
    await setup(hass, entry)
    old_coordinator = entry.runtime_data
    old_rows = {row.unique_id: row.entity_id for row in rows(hass, entry)}
    old_devices = {device.id for device in devices(hass, entry)}
    old_urls = modules(hass)
    with patch.object(old_coordinator, "async_shutdown", wraps=old_coordinator.async_shutdown) as shutdown:
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        shutdown.assert_awaited_once()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data is not old_coordinator
    assert {row.unique_id: row.entity_id for row in rows(hass, entry)} == old_rows
    assert {device.id for device in devices(hass, entry)} == old_devices
    assert modules(hass).isdisjoint(old_urls)
    assert len(modules(hass)) == 3


async def test_unload_removes_states_and_frontend_but_keeps_registry(hass, entry):
    await setup(hass, entry)
    entity_ids = {row.entity_id for row in rows(hass, entry)}
    events = []
    hass.bus.async_listen("alnor_frontend_unload", lambda event: events.append(event))
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    # HA can retain an unavailable registry placeholder after unloading.
    assert all((state := hass.states.get(entity_id)) is None or state.state == "unavailable"
               for entity_id in entity_ids)
    assert {row.entity_id for row in rows(hass, entry)} == entity_ids
    assert "alnor_frontend" not in hass.data
    assert "alnor-binding" not in hass.data[DATA_PANELS]
    assert "alnor-ventilation" not in hass.data[DATA_PANELS]
    assert not modules(hass)
    assert len(events) == 1
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert {row.entity_id for row in rows(hass, entry)} == entity_ids
    assert len(modules(hass)) == 3


async def test_remove_last_gateway_cleans_registries_and_allows_adding_again(hass, entry, gateway, discovery_io):
    await setup(hass, entry)
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.config_entries.async_get_entry(entry.entry_id) is None
    assert not rows(hass, entry)
    assert not devices(hass, entry)
    assert not modules(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"gateway": gateway.key})
    await hass.async_block_till_done()
    replacement = result["result"]
    assert replacement.state is ConfigEntryState.LOADED
    assert replacement.entry_id != entry.entry_id
    assert len(rows(hass, replacement)) == 9


async def test_two_gateways_keep_shared_frontend_until_last_removal(hass, entry):
    await setup(hass, entry)
    other = MockConfigEntry(domain=DOMAIN, version=CONFIG_ENTRY_VERSION, unique_id="alnor-brdg-58f387781784",
                            data={"host": "192.0.2.11", "port": 502, "mac": "58:f3:87:78:17:84"})
    await setup(hass, other)
    other_ids = {row.entity_id for row in rows(hass, other)}
    assert other_ids.isdisjoint({row.entity_id for row in rows(hass, entry)})
    urls = modules(hass)
    assert len(urls) == 3
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert other.state is ConfigEntryState.LOADED
    assert all(hass.states.get(entity_id) is not None for entity_id in other_ids)
    assert modules(hass) == urls
    assert "alnor-ventilation" in hass.data[DATA_PANELS]
    assert await hass.config_entries.async_remove(other.entry_id)
    await hass.async_block_till_done()
    assert not modules(hass)
    assert "alnor-ventilation" not in hass.data[DATA_PANELS]


async def test_initial_connection_failure_retries_without_creating_entities(hass, entry, gateway_io):
    gateway_io.read.side_effect = AlnorModbusError("simulated connection failure")
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert not rows(hass, entry)
    assert "alnor_frontend" not in hass.data
    gateway_io.read.side_effect = None
    gateway_io.read.return_value = gateway_io.hub
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert len(rows(hass, entry)) == 9


async def test_options_apply_to_loaded_coordinator_without_reloading(hass, entry):
    await setup(hass, entry)
    coordinator = entry.runtime_data
    result = await hass.config_entries.options.async_init(entry.entry_id)
    values = result["data_schema"]({})
    values["scan_interval"] = 45
    await hass.config_entries.options.async_configure(result["flow_id"], values)
    await hass.async_block_till_done()
    assert entry.runtime_data is coordinator
    assert coordinator.scan_interval == 45
    assert coordinator.update_interval.total_seconds() == 45


async def test_old_entry_migrates_and_unknown_future_version_is_rejected(hass, entry):
    entry = MockConfigEntry(domain=DOMAIN, version=2, unique_id=entry.unique_id, data=dict(entry.data))
    await setup(hass, entry)
    assert entry.version == CONFIG_ENTRY_VERSION
    future = MockConfigEntry(domain=DOMAIN, version=CONFIG_ENTRY_VERSION + 1,
                             unique_id="future", data=dict(entry.data))
    future.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(future.entry_id)
    await hass.async_block_till_done()
    assert future.state is ConfigEntryState.MIGRATION_ERROR


async def test_legacy_entry_discovers_and_persists_mac(hass, gateway, gateway_io):
    legacy = MockConfigEntry(domain=DOMAIN, version=2, data={"host": gateway.host, "port": 502})
    with patch("custom_components.alnor_brdg_discovery.scan_for_brdg", return_value=[gateway]):
        await setup(hass, legacy)
    assert legacy.data["mac"] == gateway.mac
    assert legacy.unique_id == f"alnor-brdg-{gateway.key}"


async def test_legacy_entry_without_matching_gateway_is_not_ready(hass, gateway):
    legacy = MockConfigEntry(domain=DOMAIN, version=2, data={"host": gateway.host, "port": 502})
    legacy.add_to_hass(hass)
    with patch("custom_components.alnor_brdg_discovery.scan_for_brdg", return_value=[]):
        assert not await hass.config_entries.async_setup(legacy.entry_id)
    assert legacy.state is ConfigEntryState.SETUP_RETRY
    assert "alnor_frontend" not in hass.data


async def test_rf_sensor_registry_survives_reload(hass, entry, gateway_io):
    gateway_io.hub.update(uids=[2], reported_bound_count=1)
    gateway_io.identity.return_value = (0x008248CE, PRODUCT_VMI_02MC02)
    await setup(hass, entry)
    rf_device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, "rf_008248ce"), entry.entry_id)
    assert rf_device is not None
    hub = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, f"brdg_{entry.unique_id.removeprefix('alnor-brdg-')}"), entry.entry_id)
    assert rf_device.via_device_id == hub.id
    co2 = next(row for row in rows(hass, entry) if row.unique_id == "rf_008248ce_co2")
    assert hass.states.get(co2.entity_id).state == "650"
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert dr.async_get(hass).async_get_device_by_identifier((DOMAIN, "rf_008248ce"), entry.entry_id).id == rf_device.id
    assert er.async_get(hass).async_get(co2.entity_id).unique_id == "rf_008248ce_co2"


async def test_frontend_failure_rolls_back_platforms_and_can_retry(hass, entry):
    entry.add_to_hass(hass)
    with patch("custom_components.alnor_brdg_discovery.frontend.add_extra_js_url", side_effect=RuntimeError("simulated JS registration failure")):
        assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert "alnor_frontend" not in hass.data
    assert "alnor-ventilation" not in hass.data[DATA_PANELS]
    assert not modules(hass)
    assert all((state := hass.states.get(row.entity_id)) is None or state.state == "unavailable"
               for row in rows(hass, entry))
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED


async def test_failed_platform_unload_keeps_frontend_and_coordinator(hass, entry):
    await setup(hass, entry)
    coordinator = entry.runtime_data
    urls = modules(hass)
    with (
        patch.object(hass.config_entries, "async_unload_platforms", return_value=False),
        patch.object(coordinator, "async_shutdown", wraps=coordinator.async_shutdown) as shutdown,
    ):
        assert not await hass.config_entries.async_unload(entry.entry_id)
        shutdown.assert_not_awaited()
    assert modules(hass) == urls
    assert "alnor-ventilation" in hass.data[DATA_PANELS]


async def test_reconfigure_loaded_gateway_changes_address_preserves_registry(hass, entry, gateway, discovery_io):
    await setup(hass, entry)
    ids = {row.entity_id for row in rows(hass, entry)}
    moved = DiscoveredGateway("192.0.2.99", 1502, gateway.mac)
    discovery_io[1].return_value = moved
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id})
    with patch.object(hass.config_entries, "async_schedule_reload", wraps=hass.config_entries.async_schedule_reload) as reload:
        await hass.config_entries.flow.async_configure(result["flow_id"], {"host": moved.host, "port": moved.port})
        await hass.async_block_till_done()
        assert reload.call_count == 1
    assert entry.runtime_data.host == moved.host
    assert entry.runtime_data.port == moved.port
    assert {row.entity_id for row in rows(hass, entry)} == ids


async def test_binding_models_keep_saved_configuration_with_translatable_states(hass, entry):
    entry = MockConfigEntry(domain=DOMAIN, version=CONFIG_ENTRY_VERSION,
                            unique_id=entry.unique_id, data=dict(entry.data),
                            options={"binding_model": "VMS-02C05"})
    await setup(hass, entry)
    entity_id = next(row.entity_id for row in rows(hass, entry) if row.unique_id.endswith("_hub_binding_model"))
    assert hass.states.get(entity_id).state == "vms-02c05"
    assert entry.runtime_data.binding_model == "VMS-02C05"
    assert entry.options["binding_model"] == "VMS-02C05"
    for model in ("vmd-02rps66", "vmd-02rps66-2", "vmi-02mc02", "vms-02c05", "vms-02hb04"):
        await hass.services.async_call("select", "select_option", {"entity_id": entity_id, "option": model}, blocking=True)
        await hass.async_block_till_done()
        assert hass.states.get(entity_id).state == model
        assert entry.options["binding_model"] == model.upper()


@pytest.mark.parametrize("scoped", [False, True])
def test_registry_lookup_compatibility(scoped):
    expected = object()
    lookup = Mock(return_value=expected)
    registry = SimpleNamespace(**{"async_get_device_by_identifier" if scoped else "async_get_device": lookup})
    assert get_entry_device(registry, "entry", (DOMAIN, "rf_008248ce")) is expected
    if scoped:
        lookup.assert_called_once_with((DOMAIN, "rf_008248ce"), "entry")
    else:
        lookup.assert_called_once_with(identifiers={(DOMAIN, "rf_008248ce")})
