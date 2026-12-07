"""The installed integration must resolve its protocol implementation via PyPI."""
from importlib.metadata import distribution, version
import json
from pathlib import Path

from custom_components import alnor_brdg_discovery as integration
from custom_components.alnor_brdg_discovery import coordinator, firmware_update, modbus_client
import pyalnor
from pyalnor import firmware_update as library_update


def test_dependency_matches_manifest_and_has_no_bundled_fallback():
    component = Path(integration.__file__).resolve().parent
    manifest = json.loads((component / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["requirements"] == ["pyalnor==0.1.0"]
    assert version("pyalnor") == "0.1.0"
    assert not (component / "pyalnor").exists()
    library_path = Path(pyalnor.__file__).resolve()
    assert not library_path.is_relative_to(component)
    assert library_path == Path(distribution("pyalnor").locate_file("pyalnor/__init__.py")).resolve()


def test_adapters_use_the_same_external_api_and_exception_classes():
    assert coordinator.AlnorDeviceApi is pyalnor.AlnorDeviceApi
    assert modbus_client.AlnorModbusError is pyalnor.AlnorModbusError
    assert firmware_update.async_install_firmware is library_update.async_install_firmware


async def test_real_gateway_setup_uses_external_api(hass, entry, gateway_io):
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert isinstance(entry.runtime_data.device_api, pyalnor.AlnorDeviceApi)
    assert type(entry.runtime_data.device_api).__module__ == "pyalnor.devices"
    assert entry.runtime_data.last_update_success
