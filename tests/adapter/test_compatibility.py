import importlib
import pathlib
import sys
import types
import unittest

class CompatibilityTests(unittest.TestCase):
    def test_installed_compatibility_exports_share_exception_classes(self):
        # Load the compatibility modules as an HA-style nested package without
        # running the integration's __init__ or importing Home Assistant.
        root = pathlib.Path(__file__).resolve().parents[2] / "custom_components/alnor_brdg_discovery"
        name = "_alnor_compat_test"
        package = types.ModuleType(name)
        package.__path__ = [str(root)]
        sys.modules[name] = package
        try:
            client = importlib.import_module(f"{name}.modbus_client")
            fw = importlib.import_module(f"{name}.firmware_update")
            impl = importlib.import_module("pyalnor.firmware_update")
            self.assertIs(client.AlnorModbusError, impl.AlnorModbusError)
            self.assertIs(fw.async_install_firmware, impl.async_install_firmware)
            for module in ("modes", "modbus_probe"):
                importlib.import_module(f"{name}.{module}")
        finally:
            for key in list(sys.modules):
                if key == name or key.startswith(name + "."):
                    del sys.modules[key]
