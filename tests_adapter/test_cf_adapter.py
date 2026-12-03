"""Exercise CF HA adapter methods with lightweight HA boundaries."""
import ast
import asyncio
import logging
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

from pyalnor import AlnorModbusError
from pyalnor.devices import FLOW_SETTING_TAGS, FLOW_STEERING_METHODS, ABSOLUTE_MAXIMUM_FLOW_TAG

ROOT = Path(__file__).resolve().parents[1]


class HAError(Exception):
    def __init__(self, **kwargs):
        super().__init__(kwargs)


def adapter_class(path, name, methods, scope):
    tree = ast.parse((ROOT / path).read_text(encoding='utf-8'))
    original = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == name)
    original.bases = []
    original.body = [node for node in original.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in methods]
    exec(compile(ast.Module(body=[original], type_ignores=[]), path, 'exec'), scope)
    return scope[name]


class AdapterFlowTests(unittest.IsolatedAsyncioTestCase):
    async def test_detection_cache_write_and_retry(self):
        scope = dict(Any=object, asyncio=asyncio, FLOW_SETTING_TAGS=FLOW_SETTING_TAGS,
                     FLOW_STEERING_METHODS=FLOW_STEERING_METHODS, ABSOLUTE_MAXIMUM_FLOW_TAG=ABSOLUTE_MAXIMUM_FLOW_TAG,
                     AlnorModbusError=AlnorModbusError, ServiceValidationError=HAError,
                     HomeAssistantError=HAError, DOMAIN='alnor_brdg_discovery', _LOGGER=logging.getLogger(__name__))
        cls = adapter_class('coordinator.py', 'AlnorCoordinator', {
            '_apply_vmd_settings', '_publish_vmd_settings', '_async_load_vmd_settings', 'async_write_flow_setting'}, scope)
        obj = cls()
        obj._vmd_setting_cache = {}
        obj._vmd_setting_tasks = {}
        obj.data = {'devices': {2: {'device_type':'vmd','rf_unique_id':'abc'}, 3: {'device_type':'humidity_sensor'}}}
        obj.async_update_listeners = lambda: None
        obj.hass = SimpleNamespace(async_create_background_task=lambda coroutine, name: asyncio.create_task(coroutine))
        metadata = {'value':123.4,'minimum':0,'maximum':500,'step':0.1,'data_type':0x11}
        obj.device_api = SimpleNamespace(read_fan_steering_method=AsyncMock(return_value=2),
            read_flow_setting=AsyncMock(side_effect=lambda *args: dict(metadata)), write_flow_setting=AsyncMock(return_value=222.2))
        obj._apply_vmd_settings(obj.data)
        task = obj._vmd_setting_tasks['abc']
        obj._apply_vmd_settings(obj.data)
        self.assertIs(obj._vmd_setting_tasks['abc'], task)
        await task
        self.assertEqual(len(obj.data['devices'][2]['flow_settings']), 10)
        self.assertEqual(obj.data['devices'][2]['fan_steering_method'], 2)
        self.assertEqual(obj.device_api.read_flow_setting.await_count, 11)
        obj._apply_vmd_settings(obj.data)
        self.assertIs(obj._vmd_setting_tasks['abc'], task)
        await obj.async_write_flow_setting(2, 'low_supply', 222.2)
        obj.device_api.write_flow_setting.assert_awaited_once_with(2, 254, 222.2)
        self.assertEqual(obj.data['devices'][2]['flow_settings']['low_supply']['value'], 222.2)
        obj.device_api.write_flow_setting.side_effect = AlnorModbusError('offline')
        with self.assertRaises(HAError):
            await obj.async_write_flow_setting(2, 'low_supply', 100)
        with self.assertRaises(HAError):
            await obj.async_write_flow_setting(2, 'invalid', 100)
        obj.data['devices'][2]['fan_steering_method'] = 0
        with self.assertRaises(HAError):
            await obj.async_write_flow_setting(2, 'low_supply', 100)
        obj._vmd_setting_cache['abc'] = {'flow_settings':{}}
        obj.device_api.read_fan_steering_method.side_effect = AlnorModbusError('timeout')
        await obj._async_load_vmd_settings(2, 'abc')
        self.assertNotIn('fan_steering_method', obj._vmd_setting_cache['abc'])
        obj.device_api.read_fan_steering_method.side_effect = None
        obj.device_api.read_fan_steering_method.return_value = 0
        await obj._async_load_vmd_settings(2, 'abc')
        self.assertEqual(obj._vmd_setting_cache['abc']['flow_settings'], {})

    async def test_number_switches_units_and_routes_without_percent_conversion(self):
        scope = dict(UnitOfVolumeFlowRate=SimpleNamespace(CUBIC_METERS_PER_HOUR='m³/h'), PERCENTAGE='%',
                     FLOW_SETTING_TAGS=FLOW_SETTING_TAGS, FLOW_STEERING_METHODS=FLOW_STEERING_METHODS,
                     HomeAssistantError=HAError, asyncio=asyncio)
        cls = adapter_class('number.py', 'AlnorVmdSpeedNumber', {
            '_device','_is_flow','_flow_setting','native_unit_of_measurement','native_min_value',
            'native_max_value','native_step','native_value','extra_state_attributes','async_set_native_value'}, scope)
        obj = cls()
        obj.uid = 2
        obj._optimistic_value = None
        obj.entity_description = SimpleNamespace(key='low_supply', minimum=0, maximum=80, step=1, tag=None, register=42003)
        device = {'low_supply':45,'fan_steering_method':0}
        obj.coordinator = SimpleNamespace(data={'devices':{2:device}})
        obj.available = True
        obj._confirm_task = None
        obj.async_write_ha_state = lambda: None
        obj.hass = SimpleNamespace(async_create_task=lambda coroutine, name: asyncio.create_task(coroutine))
        obj._async_confirm_value = AsyncMock()
        obj.coordinator.device_api = SimpleNamespace(set_speed_setting=AsyncMock())
        obj.coordinator.async_write_flow_setting = AsyncMock(return_value=280)
        self.assertEqual((obj.native_value, obj.native_unit_of_measurement, obj.native_max_value), (45,'%',80))
        await obj.async_set_native_value(40)
        obj.coordinator.device_api.set_speed_setting.assert_awaited_once_with(2, 'low_supply', 40)
        await obj._confirm_task
        obj._optimistic_value = None
        device.update(fan_steering_method=2, absolute_maximum_flow=600,
            flow_settings={'low_supply':{'value':270,'minimum':0,'maximum':600,'step':0.1}})
        self.assertEqual((obj.native_value, obj.native_unit_of_measurement, obj.native_max_value), (270,'m³/h',600))
        self.assertEqual(obj.native_step, 0.1)
        self.assertEqual(obj.extra_state_attributes['setting_tag'], 254)
        await obj.async_set_native_value(280)
        obj.coordinator.async_write_flow_setting.assert_awaited_once_with(2, 'low_supply', 280)
        self.assertEqual(obj.coordinator.device_api.set_speed_setting.await_count, 1)
        device['flow_settings'] = {}
        self.assertIsNone(obj.native_value)
