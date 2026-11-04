"""Test bundled frontend lifecycle without importing the device integration."""
import unittest
from pathlib import Path
suite = unittest.TestLoader().discover(str(Path(__file__).resolve().parents[1] / "tests"))
result = unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(not result.wasSuccessful())
