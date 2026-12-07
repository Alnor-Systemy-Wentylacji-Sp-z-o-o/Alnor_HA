"""Exercise CF HA adapter methods with lightweight HA boundaries."""
import ast
import asyncio
import logging
import math
import time
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

from pyalnor import AlnorModbusError
from pyalnor.devices import FLOW_SETTING_TAGS, FLOW_STEERING_METHODS, ABSOLUTE_MAXIMUM_FLOW_TAG
from scripts.test_support import integration_constants

ROOT = Path(__file__).resolve().parents[2] / "custom_components/alnor_brdg_discovery"


class HAError(Exception):
    def __init__(self, **kwargs):
        super().__init__(kwargs)


def adapter_class(path, name, methods, scope):
    tree = ast.parse((ROOT / path).read_text(encoding='utf-8'))
    original = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == name)
    original.bases = ([ast.copy_location(ast.Name(id='_AdapterBase', ctx=ast.Load()), original)]
                      if '_AdapterBase' in scope else [])
    original.body = [node for node in original.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in methods]
    exec(compile(ast.Module(body=[original], type_ignores=[]), path, 'exec'), scope)
    return scope[name]


class AdapterFlowTests(unittest.IsolatedAsyncioTestCase):
    def test_diagnostic_reports_the_same_confirmed_steering_value(self):
        tree = ast.parse((ROOT / 'sensor.py').read_text(encoding='utf-8'))
        mapping = next(node for node in tree.body if isinstance(node, ast.Assign)
                       and any(isinstance(target, ast.Name) and target.id == 'FAN_STEERING_STATES' for target in node.targets))
        enum_fn = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == '_enum_value')
        scope = dict(Any=object, FAN_STEERING_TAG=145, FLOW_STEERING_METHODS=FLOW_STEERING_METHODS)
        exec(compile(ast.Module(body=[mapping, enum_fn], type_ignores=[]), 'sensor.py', 'exec'), scope)
        description = next(node for node in ast.walk(tree) if isinstance(node, ast.Call)
                           and any(item.arg == 'key' and isinstance(item.value, ast.Constant)
                                   and item.value.value == 'fan_steering_method' for item in node.keywords))
        fn = next(item.value for item in description.keywords if item.arg == 'value_fn')
        value_fn = eval(compile(ast.Expression(fn), 'sensor.py', 'eval'), scope)
        cls = adapter_class('sensor.py', 'AlnorRfSensor', {'native_value', 'extra_state_attributes'}, scope)
        obj = cls()
        obj.uid = 2
        obj.entity_description = SimpleNamespace(key='fan_steering_method', value_fn=value_fn)
        data = {}
        obj.coordinator = SimpleNamespace(data={'devices':{2:data}}, filter_reset_optimistic={})
        for raw, state, cf, unit in [
            (None,'reading',None,None), (0,'demand_pwm',False,'%'),
            (1,'flow_scroll_modbus',True,'m³/h'), (2,'flow_pwm',True,'m³/h'),
            (3,'constant_pressure_pwm',False,'%'), (4,'flow_pwm_flow',True,'m³/h'),
            (99,'unrecognized',None,None),
        ]:
            data['fan_steering_method'] = raw
            self.assertEqual(obj.native_value, state)
            self.assertEqual(obj.extra_state_attributes,
                {'setting_tag':145, 'raw_value':raw, 'cf_detected':cf, 'settings_unit':unit,
                 'read_status':'reading', 'read_attempts':0, 'last_error':None, 'failed_tag':None})
        data.update(fan_steering_method=None, steering_read_status='failed',
                    settings_read_error='timeout', settings_failed_tag=145, steering_read_attempts=2)
        self.assertEqual(obj.native_value, 'read_failed')
        self.assertEqual(obj.extra_state_attributes['last_error'], 'timeout')
        self.assertEqual(obj.extra_state_attributes['failed_tag'], 145)
        self.assertEqual(obj.extra_state_attributes['read_attempts'], 2)
        obj.entity_description = SimpleNamespace(key='co2', value_fn=None)
        self.assertIsNone(obj.extra_state_attributes)

    async def test_detection_cache_write_and_retry(self):
        scope = dict(Any=object, asyncio=asyncio, math=math, FLOW_SETTING_TAGS=FLOW_SETTING_TAGS,
                     time=time,
                     VMD_SETTINGS_REFRESH_SECONDS=integration_constants()['VMD_SETTINGS_REFRESH_SECONDS'],
                     VMD_SETTINGS_RETRY_SECONDS=integration_constants()['VMD_SETTINGS_RETRY_SECONDS'],
                     FLOW_STEERING_METHODS=FLOW_STEERING_METHODS, ABSOLUTE_MAXIMUM_FLOW_TAG=ABSOLUTE_MAXIMUM_FLOW_TAG,
                     AlnorModbusError=AlnorModbusError, ServiceValidationError=HAError,
                     HomeAssistantError=HAError, DOMAIN='alnor_brdg_discovery', _LOGGER=logging.getLogger(__name__))
        cls = adapter_class('coordinator.py', 'AlnorCoordinator', {
            '_apply_vmd_settings', '_publish_vmd_settings', '_async_load_vmd_settings',
            '_normalize_flow_value', 'async_write_flow_setting'}, scope)
        obj = cls()
        obj._vmd_setting_cache = {}
        obj._vmd_setting_tasks = {}
        obj._vmd_setting_tokens = {}
        obj._vmd_setting_uids = {}
        obj._vmd_settings_next_read = {}
        obj._vmd_settings_locks = {}
        obj._recovery_generation = 0
        obj._boost_initial_read_success = set()
        obj.data = {'devices': {2: {'device_type':'vmd','rf_unique_id':'abc'}, 3: {'device_type':'humidity_sensor'}}}
        obj.async_update_listeners = lambda: None
        obj.hass = SimpleNamespace(async_create_background_task=lambda coroutine, name: asyncio.create_task(coroutine))
        metadata = {'value':123.4,'minimum':0,'maximum':500,'step':0.1,'data_type':0x11}
        obj.device_api = SimpleNamespace(read_fan_steering_method=AsyncMock(return_value=2),
            read_flow_setting=AsyncMock(side_effect=lambda uid, tag: dict(metadata, value=400) if tag == 135 else dict(metadata)), write_flow_setting=AsyncMock(return_value=222.2))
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
        for limit, value in [(400, 400.1), (600, 500.1), (None, 0), (float('nan'), 0), (True, 1), (400, float('inf')),
                             (400, -1), (400, True), (222.15, 222.15)]:
            obj.data['devices'][2]['absolute_maximum_flow'] = limit
            before = obj.device_api.write_flow_setting.await_count
            with self.subTest(limit=limit, value=value), self.assertRaises(HAError):
                await obj.async_write_flow_setting(2, 'low_supply', value)
            self.assertEqual(obj.device_api.write_flow_setting.await_count, before)
        obj.data['devices'][2]['absolute_maximum_flow'] = 400
        await obj.async_write_flow_setting(2, 'low_supply', 400)
        obj.device_api.write_flow_setting.assert_awaited_with(2, 254, 400)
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
        self.assertEqual(obj._vmd_setting_cache['abc']['settings_failed_tag'], 145)
        self.assertEqual(obj._vmd_setting_cache['abc']['steering_read_status'], 'failed')
        obj.device_api.read_fan_steering_method.side_effect = AttributeError('missing method in installed library')
        with self.assertLogs(level='WARNING'):
            await obj._async_load_vmd_settings(2, 'abc')
        self.assertIn('missing method', obj._vmd_setting_cache['abc']['settings_read_error'])
        obj.device_api.read_fan_steering_method.side_effect = None
        obj.device_api.read_fan_steering_method.return_value = 0
        await obj._async_load_vmd_settings(2, 'abc')
        self.assertEqual(obj._vmd_setting_cache['abc']['flow_settings'], {})
        self.assertEqual(obj._vmd_setting_cache['abc']['steering_read_status'], 'ready')
        self.assertNotIn('settings_read_error', obj._vmd_setting_cache['abc'])

    async def test_number_switches_units_and_routes_without_percent_conversion(self):
        scope = dict(UnitOfVolumeFlowRate=SimpleNamespace(CUBIC_METERS_PER_HOUR='m³/h'), PERCENTAGE='%',
                     FLOW_SETTING_TAGS=FLOW_SETTING_TAGS, FLOW_STEERING_METHODS=FLOW_STEERING_METHODS,
                     HomeAssistantError=HAError, asyncio=asyncio, math=math,
                     _AdapterBase=type('EntityBase', (), {'available': True}))
        cls = adapter_class('number.py', 'AlnorVmdSpeedNumber', {
            '_device','_is_flow','_flow_setting','_absolute_flow_limit','native_unit_of_measurement','native_min_value',
            'native_max_value','native_step','native_value','available','extra_state_attributes','async_set_native_value'}, scope)
        obj = cls()
        obj.uid = 2
        obj._optimistic_value = None
        obj.entity_description = SimpleNamespace(key='low_supply', minimum=0, maximum=80, step=1, tag=None, register=42003)
        device = {'low_supply':45,'fan_steering_method':0}
        obj.coordinator = SimpleNamespace(data={'devices':{2:device}})
        obj._confirm_task = None
        obj.async_write_ha_state = lambda: None
        obj.hass = SimpleNamespace(async_create_task=lambda coroutine, name: asyncio.create_task(coroutine))
        obj._async_confirm_value = AsyncMock()
        obj.coordinator.device_api = SimpleNamespace(set_speed_setting=AsyncMock())
        obj.coordinator.async_write_flow_setting = AsyncMock(return_value=280)
        self.assertEqual((obj.native_value, obj.native_unit_of_measurement, obj.native_max_value), (45,'%',80))
        self.assertTrue(obj.available)
        await obj.async_set_native_value(40)
        obj.coordinator.device_api.set_speed_setting.assert_awaited_once_with(2, 'low_supply', 40)
        await obj._confirm_task
        obj._optimistic_value = None
        device.update(fan_steering_method=2, absolute_maximum_flow=600,
            flow_settings={'low_supply':{'value':270,'minimum':0,'maximum':600,'step':0.1}})
        self.assertEqual((obj.native_value, obj.native_unit_of_measurement, obj.native_max_value), (270,'m³/h',600))
        self.assertEqual(obj.native_step, 0.1)
        self.assertEqual(obj.extra_state_attributes['setting_tag'], 254)
        self.assertNotIn('absolute_maximum_flow', obj.extra_state_attributes)
        device['absolute_maximum_flow'] = 350
        self.assertEqual(obj.native_max_value, 350)
        with self.assertRaises(HAError):
            await obj.async_set_native_value(350.1)
        obj.coordinator.async_write_flow_setting.assert_not_awaited()
        device['absolute_maximum_flow'] = 800
        self.assertEqual(obj.native_max_value, 600)
        device['absolute_maximum_flow'] = None
        self.assertEqual(obj.native_max_value, 0)
        self.assertIsNone(obj._absolute_flow_limit)
        self.assertFalse(obj.available)
        with self.assertRaises(HAError):
            await obj.async_set_native_value(0)
        device['absolute_maximum_flow'] = 600
        await obj.async_set_native_value(280)
        obj.coordinator.async_write_flow_setting.assert_awaited_once_with(2, 'low_supply', 280)
        self.assertEqual(obj.coordinator.device_api.set_speed_setting.await_count, 1)
        device['flow_settings'] = {}
        self.assertIsNone(obj.native_value)
        self.assertFalse(obj.available)
