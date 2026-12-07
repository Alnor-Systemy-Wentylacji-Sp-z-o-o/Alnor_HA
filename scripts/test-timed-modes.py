"""Exercise actual coordinator mode method without requiring an HA installation."""
import ast
import asyncio
from pathlib import Path
import pyalnor  # Resolve the installed dependency before exposing local sources.
from types import SimpleNamespace

root = Path(__file__).resolve().parents[1] / "custom_components/alnor_brdg_discovery"
tree = ast.parse((root / 'coordinator.py').read_text(encoding='utf-8'))
method = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef) and n.name == 'async_set_vmd_mode')
class ValidationError(Exception):
    def __init__(self, *args, **kwargs):
        self.translation_key = kwargs.get("translation_key")
        super().__init__(*args)
import sys

from pyalnor import AlnorDeviceApi
scope = {'DOMAIN':'alnor_brdg_discovery', 'asyncio': asyncio, 'ServiceValidationError': ValidationError}
exec(compile(ast.Module(body=[method], type_ignores=[]), 'coordinator.py', 'exec'), scope)

async def main():
    writes = []
    async def write(uid, register, value):
        writes.append((uid, register, value))
        await asyncio.sleep(0)
    obj = SimpleNamespace(data={'devices': {2: {'device_type':'vmd'}, 3: {'device_type':'humidity_sensor'}}}, _vmd_mode_locks={}, async_write_register=write)
    obj.device_api = AlnorDeviceApi(lambda: None, write_register=lambda *args: obj.async_write_register(*args))
    async def command(mode, duration=None, uid=2):
        await scope['async_set_vmd_mode'](obj, uid, mode, duration)
    for mode in (2, 3, 4):
        writes.clear()
        await command(mode, 30)
        assert writes == [(2, 41501 + mode - 2, 30)]
    for mode in (0, 1, 2, 3, 4, 5, 7):
        writes.clear()
        await command(mode)
        assert writes == [(2, 41500, mode)]
    for mode, duration, uid in [(2, 256, 2), (3, 1081, 2), (4, 0, 2), (3, 1.5, 2), (5, 30, 2), (2, 30, 3)]:
        writes.clear()
        try:
            await command(mode, duration, uid)
        except ValidationError:
            pass
        else:
            raise AssertionError('invalid command accepted')
        assert writes == []
    writes.clear()
    await asyncio.gather(command(3, 30), command(5))
    assert writes == [(2, 41502, 30), (2, 41500, 5)]
    async def failed_write(uid, register, value):
        writes.append((uid, register, value))
        raise RuntimeError('Modbus failed')
    writes.clear()
    obj.async_write_register = failed_write
    try:
        await command(4, 30)
    except RuntimeError:
        pass
    assert writes == [(2, 41503, 30)]
    print('Timed modes: write order, validation, serialization, unchanged manual commands and failures passed')

asyncio.run(main())
