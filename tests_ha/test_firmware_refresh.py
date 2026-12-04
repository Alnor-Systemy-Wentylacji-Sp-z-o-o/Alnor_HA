"""Manifest scheduling must not depend on host uptime or operating system."""

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from custom_components.alnor_brdg_discovery.const import (
    CONF_FIRMWARE_MANIFEST_URL,
    FIRMWARE_MANIFEST_REFRESH_SECONDS,
    FIRMWARE_MANIFEST_RETRY_SECONDS,
)
from custom_components.alnor_brdg_discovery.firmware_manifest import (
    FirmwareManifestError,
    FirmwareRelease,
)

COORDINATOR = "custom_components.alnor_brdg_discovery.coordinator"
URL = "https://example.invalid/manifest.json"
pytestmark = pytest.mark.usefixtures("gateway_io")


@pytest.fixture
def clock():
    value = SimpleNamespace(now=0.0)
    # Replace only the coordinator's clock, not HA/asyncio's global time.
    with patch(COORDINATOR + ".time", SimpleNamespace(monotonic=lambda: value.now)):
        yield value


async def setup(hass, entry, url=URL):
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        entry, options={CONF_FIRMWARE_MANIFEST_URL: url}
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry.runtime_data


async def refresh(hass, coordinator):
    await coordinator.async_refresh()
    await hass.async_block_till_done()


async def test_first_read_at_zero_then_six_hour_refresh(hass, entry, clock):
    with patch(
        COORDINATOR + ".async_fetch_firmware_manifest", return_value=FirmwareRelease(55)
    ) as fetch:
        coordinator = await setup(hass, entry)
        fetch.assert_awaited_once_with(hass, URL)
        assert coordinator._firmware_manifest_last_attempt == 0.0
        await refresh(hass, coordinator)
        assert fetch.await_count == 1
        clock.now = FIRMWARE_MANIFEST_REFRESH_SECONDS - 1
        await refresh(hass, coordinator)
        assert fetch.await_count == 1
        clock.now += 1
        await refresh(hass, coordinator)
        assert fetch.await_count == 2


async def test_failed_first_read_retries_then_returns_to_normal_interval(
    hass, entry, clock
):
    with patch(
        COORDINATOR + ".async_fetch_firmware_manifest",
        side_effect=[
            FirmwareManifestError("temporary failure"),
            FirmwareRelease(55),
            FirmwareRelease(56),
        ],
    ) as fetch:
        coordinator = await setup(hass, entry)
        assert (
            coordinator.last_update_success
        )  # Optional manifest failure does not break Modbus.
        assert (
            coordinator.data["hub"]["firmware_manifest_error"]
            == "manifest_fetch_failed"
        )
        fetch.assert_awaited_once()
        clock.now = FIRMWARE_MANIFEST_RETRY_SECONDS - 1
        await refresh(hass, coordinator)
        assert fetch.await_count == 1
        clock.now += 1
        await refresh(hass, coordinator)
        assert fetch.await_count == 2
        assert coordinator.data["hub"]["firmware_manifest_error"] is None
        assert coordinator.data["hub"]["latest_firmware_version"] == 55
        clock.now += FIRMWARE_MANIFEST_RETRY_SECONDS
        await refresh(hass, coordinator)
        assert fetch.await_count == 2
        clock.now = FIRMWARE_MANIFEST_RETRY_SECONDS + FIRMWARE_MANIFEST_REFRESH_SECONDS
        await refresh(hass, coordinator)
        assert fetch.await_count == 3
        assert coordinator.data["hub"]["latest_firmware_version"] == 56


async def test_changed_source_reads_immediately_at_next_poll(hass, entry, clock):
    with patch(
        COORDINATOR + ".async_fetch_firmware_manifest", return_value=FirmwareRelease(55)
    ) as fetch:
        coordinator = await setup(hass, entry)
        changed_url = "https://example.invalid/new-manifest.json"
        hass.config_entries.async_update_entry(
            entry, options={CONF_FIRMWARE_MANIFEST_URL: changed_url}
        )
        await hass.async_block_till_done()
        assert coordinator._firmware_manifest_last_attempt is None
        await refresh(hass, coordinator)
        assert fetch.await_count == 2
        fetch.assert_awaited_with(hass, changed_url)
        assert coordinator._firmware_manifest_last_attempt == 0.0


async def test_enabling_source_reads_at_next_poll(hass, entry, clock):
    with patch(
        COORDINATOR + ".async_fetch_firmware_manifest", return_value=FirmwareRelease(55)
    ) as fetch:
        coordinator = await setup(hass, entry, url="")
        fetch.assert_not_awaited()
        hass.config_entries.async_update_entry(
            entry, options={CONF_FIRMWARE_MANIFEST_URL: URL}
        )
        await hass.async_block_till_done()
        await refresh(hass, coordinator)
        fetch.assert_awaited_once_with(hass, URL)
