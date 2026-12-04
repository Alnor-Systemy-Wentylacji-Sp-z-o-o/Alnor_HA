"""Check wheel contents and import the artifact in an isolated interpreter."""

import argparse
from pathlib import Path
import subprocess
import sys
import tomllib
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--dist-dir", type=Path, default=ROOT / "pyalnor/dist")
args = parser.parse_args()
version = tomllib.loads((ROOT / "pyalnor/pyproject.toml").read_text(encoding="utf-8"))[
    "project"
]["version"]
wheel = args.dist_dir.resolve() / f"pyalnor-{version}-py3-none-any.whl"
dist_info = f"pyalnor-{version}.dist-info"
with ZipFile(wheel) as archive:
    files = archive.namelist()
    assert all(name.startswith(("pyalnor/", f"{dist_info}/")) for name in files)
    assert "pyalnor/modbus_client.py" in files
    metadata = archive.read(f"{dist_info}/METADATA").decode("utf-8")
    assert "Requires-Dist: aiohttp" in metadata
    assert "License-Expression: MIT" in metadata
    assert "License-File: LICENSE" in metadata
    license_path = f"{dist_info}/licenses/LICENSE"
    assert archive.read(license_path) == (ROOT / "pyalnor" / "LICENSE").read_bytes()

subprocess.run(
    [
        sys.executable,
        "-I",
        "-c",
        """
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
""",
        str(wheel),
    ],
    check=True,
)
