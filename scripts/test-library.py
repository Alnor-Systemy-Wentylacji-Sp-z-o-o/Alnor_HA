"""Run standalone protocol tests and separate integration boundary tests."""
import asyncio  # Load networking before the integration select.py is on sys.path.
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
suite = unittest.TestSuite([
    unittest.TestLoader().discover(str(ROOT / "pyalnor" / "tests")),
    unittest.TestLoader().discover(str(ROOT / "tests_adapter"), top_level_dir=str(ROOT / "tests_adapter")),
])
result = unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(not result.wasSuccessful())
