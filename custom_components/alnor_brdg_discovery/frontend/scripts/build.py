"""Compatibility entry point: build the complete single Alnor integration."""
from pathlib import Path
import runpy
runpy.run_path(str(Path(__file__).resolve().parents[4] / "scripts/build-integration.py"), run_name="__main__")
