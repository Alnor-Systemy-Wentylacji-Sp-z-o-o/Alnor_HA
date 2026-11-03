"""Run library tests without the HA select.py shadowing Python's select."""

# Load stdlib networking before adding the integration directory to sys.path.
import asyncio  # noqa: F401
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
suite = unittest.defaultTestLoader.discover(str(ROOT / "tests_library"))
result = unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(not result.wasSuccessful())
