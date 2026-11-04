"""Run the optional frontend companion's lifecycle contracts."""
import asyncio  # Keep the integration's select.py from shadowing stdlib select.
from pathlib import Path
import unittest
suite = unittest.TestLoader().discover(str(Path(__file__).resolve().parents[1] / "frontend" / "tests"))
result = unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(not result.wasSuccessful())
