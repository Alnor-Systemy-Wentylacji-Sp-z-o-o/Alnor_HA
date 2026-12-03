"""Check wheel contents and import the artifact in an isolated interpreter."""

from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
wheel = ROOT / "pyalnor" / "dist" / "pyalnor-0.1.0.dev6-py3-none-any.whl"
with ZipFile(wheel) as archive:
    files = archive.namelist()
    assert all(name.startswith(("pyalnor/", "pyalnor-0.1.0.dev6.dist-info/")) for name in files)
    assert "pyalnor/modbus_client.py" in files
    metadata = archive.read("pyalnor-0.1.0.dev6.dist-info/METADATA").decode()
    assert "Requires-Dist: aiohttp" in metadata
    assert "License-Expression: MIT" in metadata
    assert "License-File: LICENSE" in metadata
    license_path = "pyalnor-0.1.0.dev6.dist-info/licenses/LICENSE"
    assert archive.read(license_path) == (ROOT / "pyalnor" / "LICENSE").read_bytes()

subprocess.run(
    [sys.executable, "-I", "-c", """
import sys
sys.path.insert(0, sys.argv[1])
import pyalnor
assert sys.argv[1] in pyalnor.__file__
assert pyalnor.AlnorDeviceApi is not None
from pyalnor.firmware_manifest import parse_firmware_manifest
assert parse_firmware_manifest('53').latest_version == 53
assert 'homeassistant' not in sys.modules
assert pyalnor.effective_mode({'actual_mode': 12}) == 3
assert pyalnor.mode_confirmed({'actual_mode': 2}, 3)
assert not pyalnor.mode_confirmed({'actual_mode': 12}, 3)
assert pyalnor.encode_firmware_url('http://x')[-1] == 0
print('Isolated wheel import and public API: OK')
""", str(wheel)],
    check=True,
)
