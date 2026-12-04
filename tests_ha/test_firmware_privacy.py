"""Firmware secrets must not reach public HA states, logs or error tracebacks."""
import json
import traceback
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.alnor_brdg_discovery.const import DOMAIN, CONFIG_ENTRY_VERSION
from custom_components.alnor_brdg_discovery.firmware_manifest import FirmwareManifestError, FirmwareRelease, BUILTIN_BRDG_RELEASE
from custom_components.alnor_brdg_discovery.firmware_privacy import REDACTED
from custom_components.alnor_brdg_discovery.modbus_client import AlnorModbusError

SOURCE = "https://private-user:private-password@example.invalid/private-path-token/fw.json?unexpected=private-query-token#private-fragment"
SECRETS = (SOURCE, "private-user", "private-password", "private-path-token", "private-query-token", "private-fragment", "private-bearer-token")


def update_id(hass, entry):
    return next(row.entity_id for row in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id) if row.domain == "update")


def assert_private(text):
    for secret in SECRETS:
        assert secret not in text


@pytest.mark.parametrize("failure", [False, True])
@pytest.mark.parametrize("uptime", [0.0, 60.0, 100000.0])
async def test_custom_source_metadata_never_leaks(hass, entry, gateway_io, caplog, failure, uptime):
    entry = MockConfigEntry(domain=DOMAIN, version=CONFIG_ENTRY_VERSION, unique_id=entry.unique_id,
                            data=dict(entry.data), options={"firmware_manifest_url": SOURCE})
    entry.add_to_hass(hass)
    release = FirmwareRelease(latest_version=55, release_url=SOURCE,
                              release_summary="Authorization: Bearer private-bearer-token",
                              published_at="private-bearer-token")
    with patch("custom_components.alnor_brdg_discovery.coordinator.time",
               SimpleNamespace(monotonic=lambda: uptime)), patch(
                   "custom_components.alnor_brdg_discovery.coordinator.async_fetch_firmware_manifest",
               return_value=release, side_effect=FirmwareManifestError(f"Failed: {SOURCE}; Authorization: Bearer private-bearer-token") if failure else None) as fetch:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        fetch.assert_awaited_once_with(hass, SOURCE)
    state = hass.states.get(update_id(hass, entry))
    assert_private(json.dumps(state.as_dict(), default=str))
    assert_private(caplog.text)
    assert state.attributes["manifest_url"] == REDACTED
    assert state.attributes["manifest_error"] == ("manifest_fetch_failed" if failure else None)
    assert state.attributes.get("release_url") is None
    assert state.attributes.get("release_summary") is None
    assert state.attributes["published_at"] is None
    assert entry.options["firmware_manifest_url"] == SOURCE
    assert entry.runtime_data.firmware_manifest_url == SOURCE
    if not failure:
        assert state.attributes["latest_version"] == "55"
        assert state.attributes["last_checked"] is not None


async def test_update_failure_redacts_progress_and_exception_but_keeps_codes(hass, entry, gateway_io, caplog):
    gateway_io.hub.update(firmware_raw=48, firmware_version=48)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    entity_id = update_id(hass, entry)
    assert hass.states.get(entity_id).attributes["release_url"] == BUILTIN_BRDG_RELEASE.release_url
    snapshots = []

    async def installer(get_client, url, target, report):
        report(f"Adres pobierania: {SOURCE}", None)
        snapshots.append(json.dumps(hass.states.get(entity_id).as_dict(), default=str))
        raise AlnorModbusError(f"Bad response: {SOURCE}; Bearer private-bearer-token", exception_code=2, address=46001)

    with patch("custom_components.alnor_brdg_discovery.update.async_install_firmware", side_effect=installer):
        with pytest.raises(HomeAssistantError) as caught:
            await hass.services.async_call("update", "install", {"entity_id": entity_id}, blocking=True)
    snapshots.append(json.dumps(hass.states.get(entity_id).as_dict(), default=str))
    for text in (*snapshots, caplog.text, "".join(traceback.format_exception(caught.value)),
                 json.dumps(entry.runtime_data.firmware_update_diagnostics)):
        assert_private(text)
    assert entry.runtime_data.firmware_update_error["exception_code"] == 2
    assert entry.runtime_data.firmware_update_error["address"] == 46001
    assert hass.states.get(entity_id).attributes["in_progress"] is False
