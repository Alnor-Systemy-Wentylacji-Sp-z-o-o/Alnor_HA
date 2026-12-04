"""Actual HA flows, config entries and registries; only gateway I/O is mocked."""
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.alnor_brdg_discovery.const import CONFIG_ENTRY_VERSION, DOMAIN, PRODUCT_VMI_02MC02
from custom_components.alnor_brdg_discovery.scanner import DiscoveredGateway


@pytest.fixture(autouse=True)
def custom_integrations(enable_custom_integrations):
    """Permit discovery of the staged custom integration by HA's loader."""


@pytest.fixture
def gateway():
    return DiscoveredGateway("192.0.2.10", 502, "58:f3:87:78:17:83")


@pytest.fixture
def entry(gateway):
    return MockConfigEntry(
        domain=DOMAIN, version=CONFIG_ENTRY_VERSION,
        title=f"Alnor BRDG ({gateway.host})",
        unique_id=f"alnor-brdg-{gateway.key}",
        data={"host": gateway.host, "port": gateway.port, "mac": gateway.mac},
    )


@pytest.fixture
def mock_setup_entry():
    """Flow-only cases must not start actual polling after CREATE_ENTRY."""
    with patch("custom_components.alnor_brdg_discovery.async_setup_entry", return_value=True) as setup:
        yield setup


@pytest.fixture
def discovery_io(gateway):
    """No scan, ARP request or Modbus connection may leave the test process."""
    with (
        patch("custom_components.alnor_brdg_discovery.config_flow.scan_for_brdg", return_value=[gateway]) as scan,
        patch("custom_components.alnor_brdg_discovery.config_flow.identify_brdg_at_host", return_value=gateway) as identify,
        patch("custom_components.alnor_brdg_discovery.config_flow.probe_brdg", return_value=True) as probe,
    ):
        yield scan, identify, probe


@pytest.fixture
def gateway_io(gateway):
    """Use the real coordinator and platforms, with deterministic gateway I/O."""
    hub = {
        "firmware_raw": 53, "firmware_version": 53, "firmware_feature_version": 0,
        "binding_status": 0, "reported_bound_count": 0, "uids": [],
    }
    with (
        patch("custom_components.alnor_brdg_discovery.pyalnor.devices.AlnorDeviceApi.read_hub", side_effect=lambda: deepcopy(hub)) as read,
        patch("custom_components.alnor_brdg_discovery.pyalnor.devices.AlnorDeviceApi.read_identity", return_value=(0x008248CE, PRODUCT_VMI_02MC02)) as identity,
        patch("custom_components.alnor_brdg_discovery.pyalnor.devices.AlnorDeviceApi.read_device", return_value={"co2": 650, "ventilation_demand": 25}) as device,
        patch("custom_components.alnor_brdg_discovery.find_brdg_by_mac", return_value=gateway) as find,
        patch("custom_components.alnor_brdg_discovery.coordinator.find_brdg_by_mac", return_value=None),
        # DHCP packet monitoring is an external OS service, outside Alnor.
        patch("homeassistant.components.dhcp.async_setup", return_value=True),
    ):
        yield SimpleNamespace(hub=hub, read=read, identity=identity, device=device, find=find)
