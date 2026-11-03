"""Run update scenarios, restoring patched module globals afterwards."""
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch
from pyalnor import firmware_update

class FirmwareUpdateTests(unittest.TestCase):
    def test_gateway_update_scenarios(self):
        with patch.dict(firmware_update.__dict__):
            runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts" / "check_firmware_update.py"))
