from scripts.test_support import integration_constants
"""Verify HA snapshot policy around the extracted device API without HA."""
import ast
import logging
from pathlib import Path
import runpy
from types import SimpleNamespace
from typing import Any
import unittest
from unittest.mock import AsyncMock

from pyalnor import AlnorModbusError

ROOT = Path(__file__).resolve().parents[2] / "custom_components/alnor_brdg_discovery"
scope = dict(integration_constants())
scope.update(runpy.run_path(str(ROOT / 'identity.py')))
scope.update(Any=Any, AlnorModbusError=AlnorModbusError, UpdateFailed=RuntimeError,
             _LOGGER=logging.getLogger(__name__))
tree = ast.parse((ROOT / 'coordinator.py').read_text(encoding='utf-8'))
method = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef) and n.name == '_async_fetch_data')
exec(compile(ast.Module(body=[method], type_ignores=[]), 'coordinator.py', 'exec'), scope)


class AdapterTests(unittest.IsolatedAsyncioTestCase):
    async def test_snapshot_keeps_cache_names_hidden_devices_and_binding_selection(self):
        api = SimpleNamespace(
            read_hub=AsyncMock(return_value=dict(firmware_raw=53, firmware_version=53,
                firmware_feature_version=0, binding_status=4, reported_bound_count=2, uids=[2, 3])),
            read_identity=AsyncMock(side_effect=[(0x12345678, 0x0001C8A0), (0x22222222, 0x0001C845)]),
            read_device=AsyncMock(return_value={'actual_mode': 12, 'timer_remaining': 20}),
            read_speed_settings=AsyncMock(return_value={}),
        )
        obj = SimpleNamespace(
            device_api=api, _invalid_rf_issue_uids=set(), binding_uid=2,
            entry=SimpleNamespace(data={'ignored_rf_devices': ['22222222']}),
            data={'devices': {2: {'rf_unique_id':'12345678', 'low_supply': 30, 'boost_supply': 90}}},
            _async_read_boost_settings=AsyncMock(return_value={}),
            _async_delete_invalid_rf_issue=lambda uid: None,
            _effective_latest_firmware_version=53, host='test-host', port=502,
            mac='00:11:22:33:44:55', binding_model='VMD-02RPS66-2',
        )
        obj._store_binding_uid = lambda uid: setattr(obj, 'binding_uid', uid)
        result = await scope['_async_fetch_data'](obj)
        self.assertEqual(obj.binding_uid, 4)
        self.assertEqual(set(result['devices']), {2})
        device = result['devices'][2]
        self.assertEqual(device['rf_unique_id'], '12345678')
        self.assertEqual(device['model'], 'Rekuperator')
        self.assertEqual((device['actual_mode'], device['timer_remaining']), (12, 20))
        self.assertEqual((device['low_supply'], device['boost_supply']), (30, 90))
        self.assertTrue(result['hub']['firmware_is_current'])
        api.read_device.assert_awaited_once_with(2, 0x0001C8A0)

    async def test_transport_error_remains_a_coordinator_failure(self):
        obj = SimpleNamespace(device_api=SimpleNamespace(read_hub=AsyncMock(side_effect=AlnorModbusError('offline'))))
        with self.assertRaisesRegex(RuntimeError, 'Communication with Alnor BRDG failed'):
            await scope['_async_fetch_data'](obj)
