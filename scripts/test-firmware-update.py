"""Check integration firmware policy and run standalone protocol scenarios."""
import ast
import asyncio  # Load stdlib networking before the integration select.py.
from pathlib import Path
import pyalnor  # Resolve the installed dependency before exposing local sources.
import runpy
import sys
from unittest.mock import patch

REPOSITORY = Path(__file__).resolve().parents[1]
ROOT = REPOSITORY / "custom_components/alnor_brdg_discovery"
sys.path.insert(0, str(REPOSITORY))
from pyalnor import firmware_update

manifest = ast.parse((ROOT / "firmware_manifest.py").read_text(encoding="utf-8"))
url = next(ast.literal_eval(n.value) for n in manifest.body if isinstance(n, ast.Assign)
           and any(isinstance(t, ast.Name) and t.id == "BUILTIN_BRDG_DOWNLOAD_URL" for t in n.targets))
assert url == "http://su-cloud-production-fw.storage.googleapis.com/0001c848/53"
with patch.dict(firmware_update.__dict__):
    runpy.run_path(str(REPOSITORY / "pyalnor" / "scripts" / "check_firmware_update.py"))
