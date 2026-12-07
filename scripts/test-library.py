"""Run standalone protocol tests and separate integration boundary tests."""
import asyncio  # Load networking before the integration select.py is on sys.path.
from importlib.metadata import version
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
# Resolve the published implementation BEFORE exposing the repository's local
# source project to unittest discovery and the integration adapter helpers.
import pyalnor
assert version("pyalnor") == "0.1.0"
assert not Path(pyalnor.__file__).resolve().is_relative_to(ROOT / "pyalnor")
print(f"Testing installed pyalnor {version('pyalnor')}: {pyalnor.__file__}", flush=True)
sys.path.insert(0, str(ROOT))
suite = unittest.TestSuite([
    unittest.TestLoader().discover(str(ROOT / "pyalnor" / "tests")),
    unittest.TestLoader().discover(str(ROOT / "tests_adapter"), top_level_dir=str(ROOT / "tests_adapter")),
])
result = unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(not result.wasSuccessful())
