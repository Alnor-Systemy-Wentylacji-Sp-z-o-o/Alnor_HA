"""Real coordinator recovery with controlled gateway/scanner I/O, no hardware."""

import asyncio
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import (
    device_registry as dr,
    entity_registry as er,
    issue_registry as ir,
)

from custom_components.alnor_brdg_discovery.const import (
    DOMAIN,
    PRODUCT_VMD_02RPS66_2,
    VMD_SETTINGS_REFRESH_SECONDS,
    VMD_SETTINGS_RETRY_SECONDS,
)
from custom_components.alnor_brdg_discovery.modbus_client import AlnorModbusError
from custom_components.alnor_brdg_discovery.pyalnor.devices import FLOW_SETTING_TAGS
from custom_components.alnor_brdg_discovery.scanner import (
    DiscoveredGateway,
    find_brdg_by_mac,
)
from custom_components.alnor_brdg_discovery import _current_rf_uid_map
from custom_components.alnor_brdg_discovery.const import CONF_RF_UID_MAP

RF = "008248ce"
COORDINATOR = "custom_components.alnor_brdg_discovery.coordinator"
SCANNER = "custom_components.alnor_brdg_discovery.scanner"


@pytest.fixture
def clock():
    clock = SimpleNamespace(value=10000.0)
    with patch(COORDINATOR + ".time", SimpleNamespace(monotonic=lambda: clock.value)):
        yield clock


@pytest.fixture
def vmd_io(gateway_io):
    gateway_io.hub.update(uids=[2], reported_bound_count=1)
    gateway_io.identity.return_value = (0x008248CE, PRODUCT_VMD_02RPS66_2)
    state = SimpleNamespace(
        method=2,
        maximum=600,
        values={key: 100 for key in FLOW_SETTING_TAGS},
        fail_tag=None,
    )
    api = "custom_components.alnor_brdg_discovery.pyalnor.devices.AlnorDeviceApi"

    def flow(uid, tag):
        if tag == state.fail_tag:
            raise AlnorModbusError("RF setting read timeout")
        value = (
            state.maximum
            if tag == 135
            else state.values[
                next(key for key, value in FLOW_SETTING_TAGS.items() if value == tag)
            ]
        )
        return {
            "value": value,
            "minimum": 0,
            "maximum": 1000,
            "step": 0.1,
            "data_type": 0x11,
        }

    with (
        patch(
            api + ".read_speed_settings",
            return_value={"low_supply": 40, "high_supply": 80},
        ) as speed,
        patch(api + ".read_percent_setting", return_value=90),
        patch(
            api + ".read_fan_steering_method", side_effect=lambda uid: state.method
        ) as steering,
        patch(api + ".read_flow_setting", side_effect=flow) as read,
        patch(
            api + ".write_flow_setting", side_effect=lambda uid, tag, value: value
        ) as write,
    ):
        yield SimpleNamespace(
            state=state,
            speed=speed,
            read=read,
            steering=steering,
            write=write,
            flow=flow,
        )


async def start(hass, entry):
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, entry.runtime_data)
    return entry.runtime_data


async def settle(hass, coordinator):
    await asyncio.gather(
        *coordinator._vmd_setting_tasks.values(), return_exceptions=True
    )
    await hass.async_block_till_done()


async def refresh(hass, coordinator):
    await coordinator.async_refresh()
    await settle(hass, coordinator)


async def test_runtime_ip_recovery_keeps_ids_and_serialized_client(
    hass, entry, gateway_io, gateway, clock
):
    # First recovery must also work during the initial cooldown-length uptime.
    clock.value = 1
    coordinator = await start(hass, entry)
    client = coordinator.client
    entities = {
        row.entity_id
        for row in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    }
    device_ids = {
        d.id
        for d in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    }
    coordinator.recovery_failure_threshold = 2
    moved = DiscoveredGateway("192.0.2.99", gateway.port, gateway.mac)

    def read():
        if coordinator.client.host == gateway.host:
            raise AlnorModbusError("offline at old IP")
        return deepcopy(gateway_io.hub)

    gateway_io.read.side_effect = read
    with patch(COORDINATOR + ".find_brdg_by_mac", return_value=moved) as find:
        await refresh(hass, coordinator)
        assert not coordinator.last_update_success
        assert coordinator.data["hub"]["firmware_version"] == 53
        find.assert_not_awaited()
        await refresh(hass, coordinator)
        find.assert_awaited_once()
    assert coordinator.last_update_success
    assert coordinator.client is client
    assert (
        client.host
        == entry.data["host"]
        == coordinator.data["hub"]["host"]
        == moved.host
    )
    assert {
        row.entity_id
        for row in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    } == entities
    assert {
        d.id
        for d in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    } == device_ids


async def test_recovery_cooldown_and_repairs_require_good_read(
    hass, entry, gateway_io, gateway, clock
):
    coordinator = await start(hass, entry)
    coordinator.recovery_failure_threshold = 1
    gateway_io.read.side_effect = AlnorModbusError("offline")
    registry = ir.async_get(hass)
    with patch(COORDINATOR + ".find_brdg_by_mac", return_value=None) as find:
        await refresh(hass, coordinator)
        assert registry.async_get_issue(DOMAIN, coordinator.gateway_issue_id)
        await refresh(hass, coordinator)
        assert find.await_count == 1
        clock.value += coordinator.recovery_cooldown_seconds
        find.return_value = gateway
        await refresh(hass, coordinator)
        assert find.await_count == 2
        assert not coordinator.last_update_success
        assert registry.async_get_issue(DOMAIN, coordinator.gateway_issue_id)
    gateway_io.read.side_effect = lambda: deepcopy(gateway_io.hub)
    await refresh(hass, coordinator)
    assert coordinator.last_update_success
    assert registry.async_get_issue(DOMAIN, coordinator.gateway_issue_id) is None


async def test_concurrent_recovery_is_coalesced_and_wrong_mac_is_rejected(
    hass, entry, gateway_io, gateway, clock
):
    coordinator = await start(hass, entry)

    async def find(*args, **kwargs):
        await asyncio.sleep(0)
        return gateway

    with patch(COORDINATOR + ".find_brdg_by_mac", side_effect=find) as finder:
        assert await asyncio.gather(
            coordinator.async_recover_gateway(force=True),
            coordinator.async_recover_gateway(force=True),
        ) == [True, True]
        finder.assert_awaited_once()
    wrong = DiscoveredGateway("192.0.2.99", 502, "58:f3:87:78:17:84")
    with patch(COORDINATOR + ".find_brdg_by_mac", return_value=wrong):
        assert not await coordinator.async_recover_gateway(force=True)
    assert coordinator.host == gateway.host


async def test_cf_refresh_updates_external_changes_and_limits(
    hass, entry, vmd_io, clock
):
    coordinator = await start(hass, entry)
    cache = coordinator._vmd_setting_cache[RF]
    assert cache["absolute_maximum_flow"] == 600
    assert vmd_io.read.await_count == 11
    vmd_io.state.maximum = 350
    vmd_io.state.values["low_supply"] = 220
    await refresh(hass, coordinator)
    assert vmd_io.read.await_count == 11
    clock.value += VMD_SETTINGS_REFRESH_SECONDS
    await refresh(hass, coordinator)
    assert cache["absolute_maximum_flow"] == 350
    assert cache["flow_settings"]["low_supply"]["value"] == 220
    assert vmd_io.read.await_count == 22
    row = er.async_get(hass).async_get_entity_id(
        "number", DOMAIN, f"rf_{RF}_low_supply"
    )
    assert hass.states.get(row).state == "220"
    assert hass.states.get(row).attributes["max"] == 350


async def test_cf_failed_refresh_keeps_snapshot_and_retries(hass, entry, vmd_io, clock):
    coordinator = await start(hass, entry)
    cache = coordinator._vmd_setting_cache[RF]
    previous = deepcopy(cache["flow_settings"])
    vmd_io.state.values["low_supply"] = 240
    vmd_io.state.fail_tag = FLOW_SETTING_TAGS["high_supply"]
    clock.value += VMD_SETTINGS_REFRESH_SECONDS
    await refresh(hass, coordinator)
    assert coordinator.last_update_success
    assert cache["flow_settings"] == previous
    assert cache["settings_write_ready"] is False
    count = vmd_io.read.await_count
    await refresh(hass, coordinator)
    assert vmd_io.read.await_count == count
    vmd_io.state.fail_tag = None
    clock.value += VMD_SETTINGS_RETRY_SECONDS
    await refresh(hass, coordinator)
    assert cache["settings_write_ready"] is True
    assert cache["flow_settings"]["low_supply"]["value"] == 240


@pytest.mark.parametrize("method", [0, 2])
async def test_cf_switches_units_without_reload(hass, entry, vmd_io, clock, method):
    vmd_io.state.method = method
    coordinator = await start(hass, entry)
    row = er.async_get(hass).async_get_entity_id(
        "number", DOMAIN, f"rf_{RF}_low_supply"
    )
    assert hass.states.get(row).attributes["unit_of_measurement"] == (
        "m³/h" if method == 2 else "%"
    )
    vmd_io.state.method = 2 if method == 0 else 0
    clock.value += VMD_SETTINGS_REFRESH_SECONDS
    await refresh(hass, coordinator)
    assert hass.states.get(row).attributes["unit_of_measurement"] == (
        "%" if method == 2 else "m³/h"
    )


async def test_cf_write_rechecks_live_maximum_and_clears_failed_optimism(
    hass, entry, vmd_io, clock
):
    coordinator = await start(hass, entry)
    row = er.async_get(hass).async_get_entity_id(
        "number", DOMAIN, f"rf_{RF}_low_supply"
    )
    vmd_io.state.maximum = 200
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "number", "set_value", {"entity_id": row, "value": 300}, blocking=True
        )
    vmd_io.write.assert_not_awaited()
    assert hass.states.get(row).attributes["max"] == 200
    vmd_io.write.side_effect = AlnorModbusError("write failed")
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "number", "set_value", {"entity_id": row, "value": 150}, blocking=True
        )
    vmd_io.state.values["low_supply"] = 175
    await refresh(hass, coordinator)
    assert hass.states.get(row).state == "175"


async def test_partial_percent_read_keeps_same_rf_values_only(
    hass, entry, vmd_io, clock, gateway_io
):
    vmd_io.state.method = 0
    coordinator = await start(hass, entry)
    vmd_io.speed.return_value = {"low_supply": 50}
    await refresh(hass, coordinator)
    assert coordinator.data["devices"][2]["low_supply"] == 50
    assert coordinator.data["devices"][2]["high_supply"] == 80
    gateway_io.identity.return_value = (0x008249CF, PRODUCT_VMD_02RPS66_2)
    # Inspect before the platform reload: a new RF identity at the same UID
    # must never receive the old unit's missing percentage settings.
    snapshot = await coordinator._async_fetch_data()
    assert "high_supply" not in snapshot["devices"][2]


async def test_scanner_rejects_stale_dhcp_at_reassigned_ip(hass, gateway_io, gateway):
    new = "192.0.2.99"
    with (
        patch(
            SCANNER + "._dhcp_candidates",
            return_value={gateway.host: gateway.mac, new: gateway.mac},
        ),
        patch(
            SCANNER + "._read_arp_table",
            return_value={gateway.host: "58:f3:87:78:17:84", new: gateway.mac},
        ),
        patch(SCANNER + "._verify_with_retries", return_value=True) as verify,
    ):
        result = await find_brdg_by_mac(hass, gateway.mac, preferred_host=gateway.host)
    assert result.host == new
    verify.assert_awaited_once_with(new, 502)


async def test_scanner_rechecks_arp_after_probe(hass, gateway_io, gateway):
    with (
        patch(SCANNER + "._dhcp_candidates", return_value={gateway.host: gateway.mac}),
        patch(
            SCANNER + "._read_arp_table",
            side_effect=[
                {gateway.host: gateway.mac},
                {gateway.host: "58:f3:87:78:17:84"},
            ],
        ),
        patch(SCANNER + "._verify_with_retries", return_value=True),
        patch(SCANNER + "._scan_for_brdg_unlocked", return_value=[]),
    ):
        assert (
            await find_brdg_by_mac(hass, gateway.mac, preferred_host=gateway.host)
            is None
        )


async def test_incomplete_identity_defers_removal_even_after_uid_move(hass, entry):
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, CONF_RF_UID_MAP: {RF: 2}}
    )
    coordinator = SimpleNamespace(
        data={"hub": {"uids": [3]}, "devices": {3: {"communication_error": True}}}
    )
    assert _current_rf_uid_map(entry, coordinator) == {RF: 2}
    coordinator.data["devices"][3] = {"rf_unique_id": RF}
    assert _current_rf_uid_map(entry, coordinator) == {RF: 3}
    coordinator.data["devices"] = {}
    coordinator.data["hub"]["uids"] = []
    assert _current_rf_uid_map(entry, coordinator) == {}


async def test_cf_refresh_serializes_with_write(hass, entry, vmd_io, clock):
    coordinator = await start(hass, entry)
    reading = asyncio.Event()
    release = asyncio.Event()

    async def flow(uid, tag):
        if tag == 135 and not release.is_set():
            reading.set()
            await release.wait()
        return vmd_io.flow(uid, tag)

    vmd_io.read.side_effect = flow
    clock.value += VMD_SETTINGS_REFRESH_SECONDS
    await coordinator.async_refresh()
    await reading.wait()
    write = asyncio.create_task(
        coordinator.async_write_flow_setting(2, "low_supply", 180)
    )
    await asyncio.sleep(0)
    vmd_io.write.assert_not_awaited()
    release.set()
    assert await write == 180
    await settle(hass, coordinator)
    assert coordinator.data["devices"][2]["flow_settings"]["low_supply"]["value"] == 180


async def test_recovery_cancels_stale_cf_read(hass, entry, vmd_io, clock, gateway):
    coordinator = await start(hass, entry)
    reading = asyncio.Event()

    async def blocked(uid, tag):
        reading.set()
        await asyncio.Event().wait()

    vmd_io.read.side_effect = blocked
    clock.value += VMD_SETTINGS_REFRESH_SECONDS
    await coordinator.async_refresh()
    await reading.wait()
    old_task = coordinator._vmd_setting_tasks[RF]
    with patch(COORDINATOR + ".find_brdg_by_mac", return_value=gateway):
        assert await coordinator.async_recover_gateway(force=True)
    assert old_task.cancelled()
    vmd_io.read.side_effect = vmd_io.flow
    vmd_io.state.values["low_supply"] = 210
    await refresh(hass, coordinator)
    assert coordinator.data["devices"][2]["flow_settings"]["low_supply"]["value"] == 210


async def test_cf_write_rejects_external_mode_change(hass, entry, vmd_io, clock):
    coordinator = await start(hass, entry)
    vmd_io.state.method = 0
    with pytest.raises(HomeAssistantError):
        await coordinator.async_write_flow_setting(2, "low_supply", 180)
    vmd_io.write.assert_not_awaited()
    assert coordinator.data["devices"][2]["fan_steering_method"] == 0
    assert coordinator.data["devices"][2]["flow_settings"] == {}


async def test_rf_identity_timeout_and_uid_move_preserve_registry(
    hass, entry, vmd_io, clock, gateway_io
):
    coordinator = await start(hass, entry)
    entities = {
        row.unique_id: row.entity_id
        for row in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    }
    device_ids = {
        device.id
        for device in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    }
    gateway_io.hub["uids"] = [3]
    gateway_io.identity.side_effect = AlnorModbusError("RF identity timeout")
    await refresh(hass, coordinator)
    assert entry.runtime_data is coordinator
    assert {
        row.unique_id: row.entity_id
        for row in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    } == entities
    gateway_io.identity.side_effect = None
    await refresh(hass, coordinator)
    await settle(hass, entry.runtime_data)
    assert entry.data[CONF_RF_UID_MAP] == {RF: 3}
    assert {
        row.unique_id: row.entity_id
        for row in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    } == entities
    assert {
        device.id
        for device in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    } == device_ids
