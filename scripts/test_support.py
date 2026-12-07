"""Import integration adapters without executing HA integration setup."""
import asyncio  # Load stdlib select before adding the integration directory.
import importlib
from pathlib import Path
import sys
from types import ModuleType


def integration_constants():
    name = '_alnor_boundary_test'
    if name not in sys.modules:
        package = ModuleType(name)
        package.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components/alnor_brdg_discovery")]
        sys.modules[name] = package
    return vars(importlib.import_module(name + '.const'))
