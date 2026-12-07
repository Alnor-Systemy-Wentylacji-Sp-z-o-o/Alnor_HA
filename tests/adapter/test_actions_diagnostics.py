"""Real schemas and adapter code, with minimal HA service/exception doubles."""
import ast
import asyncio
from copy import deepcopy
import importlib
import json
from pathlib import Path
from string import Formatter
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch
import voluptuous as vol
import yaml
from scripts.test_support import integration_constants

ROOT = Path(__file__).resolve().parents[2] / "custom_components/alnor_brdg_discovery"

class HAError(Exception):
    def __init__(self, *args, **kwargs):
        self.translation_key = kwargs.get('translation_key')
        self.translation_domain = kwargs.get('translation_domain')
        super().__init__(*args)

class AdapterTestCase(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        integration_constants()
        self.package = '_alnor_boundary_test'
        names = ['homeassistant','homeassistant.core','homeassistant.config_entries',
                 'homeassistant.exceptions','homeassistant.helpers','homeassistant.helpers.service']
        modules = {name:ModuleType(name) for name in names}
        modules['homeassistant.core'].HomeAssistant = object
        modules['homeassistant.core'].ServiceCall = object
        modules['homeassistant.core'].callback = lambda fn:fn
        modules['homeassistant.config_entries'].ConfigEntry = object
        modules['homeassistant.exceptions'].ServiceValidationError = HAError
        modules['homeassistant.helpers.service'].async_register_platform_entity_service = self.register = Mock()
        modules['homeassistant.helpers.service'].async_register_batched_platform_entity_service = self.register_batch = Mock()
        self.patcher = patch.dict(sys.modules, modules)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        for name in ('services', 'diagnostics'):
            sys.modules.pop(self.package+'.'+name, None)
        self.actions = importlib.import_module(self.package+'.services')
        self.diagnostics = importlib.import_module(self.package+'.diagnostics')
        self.addCleanup(lambda:[sys.modules.pop(self.package+'.'+n,None) for n in ('services','diagnostics')])

class ActionTests(AdapterTestCase):
    async def test_registers_without_entries_and_preserves_action_ids(self):
        hass = SimpleNamespace()
        self.actions.async_register_actions(hass)
        calls = [*self.register.call_args_list, *self.register_batch.call_args_list]
        self.assertEqual([c.args[2] for c in calls], ['set_operating_mode','set_timed_mode','set_timed_speed'])
        self.assertEqual([c.kwargs['entity_domain'] for c in calls], ['fan','fan','select'])
        for call in calls:
            self.assertEqual(call.args[:2], (hass,'alnor_brdg_discovery'))
        self.assertIs(self.register_batch.call_args.kwargs['func'], self.actions._async_set_timed_speed)

    async def test_duration_schema_rejects_truncation_boolean_nonfinite_and_limits(self):
        self.actions.async_register_actions(SimpleNamespace())
        schema = vol.Schema(self.register.call_args.kwargs['schema'])
        for value in (1, 1080, 30.0, '30'):
            self.assertEqual(schema({'mode':'medium','duration':value})['duration'], int(float(value)))
        for value in (0,1081,1.5,True,False,float('nan'),float('inf'),10**1000,None,'abc'):
            with self.assertRaises(vol.Invalid):
                schema({'mode':'low','duration':value})
        for mode in ('auto','off','invalid'):
            with self.assertRaises(vol.Invalid):
                schema({'mode':mode,'duration':30})

    async def test_device_area_targets_skip_unrelated_selects_explicit_wrong_target_fails_before_writes(self):
        unit = SimpleNamespace(entity_id='select.mode', async_set_timed_speed=AsyncMock())
        bypass = SimpleNamespace(entity_id='select.bypass')
        call = SimpleNamespace(data={'mode':'low','duration':30,'device_id':['unit']})
        await self.actions._async_set_timed_speed([unit,bypass],call)
        unit.async_set_timed_speed.assert_awaited_once_with(mode='low', duration=30)
        unit.async_set_timed_speed.reset_mock()
        call.data['entity_id'] = ['select.mode','select.bypass']
        with self.assertRaises(HAError) as caught:
            await self.actions._async_set_timed_speed([unit,bypass],call)
        self.assertEqual(caught.exception.translation_key,'unsupported_action_target')
        unit.async_set_timed_speed.assert_not_called()
        with self.assertRaises(HAError):
            await self.actions._async_set_timed_speed([bypass],call)
        call.data['entity_id'] = 'select.mode'
        unit.async_set_timed_speed.side_effect = HAError(translation_key='command_failed')
        with self.assertRaises(HAError):
            await self.actions._async_set_timed_speed([unit],call)

class DiagnosticsTests(AdapterTestCase):
    async def test_redacts_all_sources_without_mutating_and_preserves_distinct_map_rows(self):
        secret_url='https://user:password@private-host/path?token=secret-token'
        data = {'host':'192.0.2.123','mac':'aa:bb:cc:dd:ee:ff','rf_uid_map':{'12345678':2,'abcdef01':3},
                'ignored_rf_devices':['87654321'], 'boost_setting_cache':{'12345678':{'boost_supply':90}},
                'firmware_manifest_cache':{'source_url':secret_url,'release_url':secret_url,'release_summary':'private-note','latest_version':53}}
        snapshot = {'hub':{'host':data['host'],'mac':data['mac'],'firmware_version':48,'firmware_manifest_error':f'HTTP failure at {secret_url}'},
                    'devices':{2:{'rf_unique_id':'12345678','rf_address':305419896,'model':'Rekuperator','device_type':'vmd','actual_mode':12,'timer_remaining':25,'absolute_maximum_flow':600}}}
        history=[{'time':'2026-11-04T10:00:00+00:00','status':secret_url}]
        coordinator=SimpleNamespace(data=snapshot,firmware_update_diagnostics=history,
            firmware_update_error={'exception_type':'AlnorProtocolError','exception_code':2,'address':46001},
            last_update_success=True, scan_interval=30,_consecutive_update_failures=0)
        entry=SimpleNamespace(title='Office '+data['host'],version=4,data=data,options={'firmware_manifest_url':secret_url},runtime_data=coordinator)
        before=deepcopy((data,snapshot,history,entry.options))
        result=await self.diagnostics.async_get_config_entry_diagnostics(None,entry)
        serialized=json.dumps(result)
        self.assertNotIn('absolute_maximum_flow', serialized)
        for secret in ('192.0.2.123','aa:bb:cc:dd:ee:ff','12345678','abcdef01','87654321','305419896','user:password','secret-token','private-host','private-note','Office'):
            self.assertNotIn(secret,serialized)
        self.assertEqual((data,snapshot,history,entry.options),before)
        self.assertEqual(result['config_entry']['data']['rf_uid_map'],{'device_1':2,'device_2':3})
        self.assertEqual(result['coordinator']['data']['devices'][2]['timer_remaining'],25)
        self.assertEqual(result['coordinator']['firmware_update_error']['exception_code'],2)
        self.assertEqual(result['coordinator']['data']['devices'][2]['model'],'Rekuperator')

    async def test_failed_setup_and_unusual_values_are_serializable(self):
        entry=SimpleNamespace(version=4,data={},options={})
        result=await self.diagnostics.async_get_config_entry_diagnostics(None,entry)
        self.assertIsNone(result['coordinator']['last_update_success'])
        self.assertEqual(result['coordinator']['data'],{})
        result=self.diagnostics._redact_runtime_data({'time':'private-title','unknown':object(),'items':('secret',1,None), 'invalid_float':float('nan')})
        self.assertIsNone(result['invalid_float'])
        self.assertNotIn('private-title',json.dumps(result,allow_nan=False))
        self.assertNotIn('secret',json.dumps(result))

class TranslationTests(unittest.TestCase):
    def test_action_fields_and_selectors_have_translations_and_placeholders_match(self):
        services=yaml.safe_load((ROOT/'services.yaml').read_text(encoding='utf-8'))
        source=json.loads((ROOT/'strings.json').read_text(encoding='utf-8'))
        self.assertEqual(set(services),set(source['services']))
        for name, service in services.items():
            self.assertNotIn('name',service)
            self.assertNotIn('description',service)
            translated=source['services'][name]
            self.assertTrue(translated['name'] and translated['description'])
            self.assertEqual(set(service['fields']),set(translated['fields']))
            for field, config in service['fields'].items():
                self.assertTrue(translated['fields'][field]['name'])
                selector=config['selector'].get('select')
                if selector:
                    self.assertEqual(set(selector['options']),set(source['selector'][selector['translation_key']]['options']))
        def leaves(obj,prefix=()):
            if isinstance(obj,dict):
                return {p:v for k,item in obj.items() for p,v in leaves(item,(*prefix,k)).items()}
            return {prefix:obj}
        originals=leaves(source)
        for path in (ROOT/'translations').glob('*.json'):
            translated=leaves(json.loads(path.read_text(encoding='utf-8')))
            self.assertEqual(set(originals),set(translated))
            for key,value in originals.items():
                placeholders=lambda text:{name for _,name,_,_ in Formatter().parse(text) if name}
                self.assertEqual(placeholders(value),placeholders(translated[key]), (path,key))

class ActionTranslationContractTests(unittest.TestCase):
    def test_registration_lives_in_setup_and_exception_keys_resolve(self):
        setup=ast.parse((ROOT/'__init__.py').read_text(encoding='utf-8'))
        method=next(n for n in setup.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='async_setup')
        self.assertTrue(any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='async_register_actions' for n in ast.walk(method)))
        source=json.loads((ROOT/'strings.json').read_text(encoding='utf-8'))
        for filename in ('fan.py','select.py','coordinator.py','update.py','services.py'):
            tree=ast.parse((ROOT/filename).read_text(encoding='utf-8'))
            for node in ast.walk(tree):
                if not isinstance(node,ast.Call):
                    continue
                if isinstance(node.func,ast.Attribute) and filename in ('fan.py','select.py'):
                    self.assertNotEqual(node.func.attr,'async_register_entity_service')
                if not isinstance(node.func,ast.Name) or node.func.id not in ('HomeAssistantError','ServiceValidationError'):
                    continue
                self.assertFalse(node.args, (filename, node.lineno))
                args={kw.arg:kw.value for kw in node.keywords}
                self.assertIn('translation_domain',args)
                self.assertIn('translation_key',args)
                key=args['translation_key']
                if isinstance(key,ast.Constant):
                    message=source['exceptions'][key.value]['message']
                    placeholders={name for _,name,_,_ in Formatter().parse(message) if name}
                    given=args.get('translation_placeholders')
                    self.assertEqual(placeholders, {k.value for k in given.keys} if isinstance(given,ast.Dict) else set())

class FirmwareAdapterTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        from datetime import datetime, timezone
        from pyalnor import AlnorModbusError, FirmwareUpdateTimeout, decode_firmware_version
        self.ModbusError, self.Timeout = AlnorModbusError, FirmwareUpdateTimeout
        tree=ast.parse((ROOT/'update.py').read_text(encoding='utf-8'))
        method=next(n for n in ast.walk(tree) if isinstance(n,ast.AsyncFunctionDef) and n.name=='async_install')
        self.installer=AsyncMock(return_value=53)
        self.scope=dict(datetime=datetime,timezone=timezone,DOMAIN='alnor_brdg_discovery',
                        ServiceValidationError=HAError,HomeAssistantError=HAError,
                        AlnorModbusError=AlnorModbusError,FirmwareUpdateTimeout=FirmwareUpdateTimeout,
                        UpdateEntityFeature=SimpleNamespace(INSTALL=1),
                        BUILTIN_BRDG_RELEASE=SimpleNamespace(latest_version=53),
                        BUILTIN_BRDG_DOWNLOAD_URL='http://example.com/fw',async_install_firmware=self.installer,
                        decode_firmware_version=decode_firmware_version,_LOGGER=Mock())
        integration_constants()
        self.scope['redact_progress_urls'] = importlib.import_module('_alnor_boundary_test.firmware_privacy').redact_progress_urls
        self.scope['localize_firmware_progress'] = importlib.import_module('_alnor_boundary_test.firmware_messages').localize_firmware_progress
        exec(compile(ast.Module(body=[method],type_ignores=[]),'update.py','exec'),self.scope)
        self.entity=SimpleNamespace(_installing=False,supported_features=1,async_write_ha_state=Mock(),
            hass=SimpleNamespace(config=SimpleNamespace(language='pl')),
            coordinator=SimpleNamespace(client=object(),data={'hub':{'firmware_version':48}},async_set_updated_data=Mock()))

    async def test_preconditions_are_translated_and_do_not_start_update(self):
        for installing,features,version,backup,key in [
            (True,1,None,False,'update_already_in_progress'),
            (False,1,'54',False,'unsupported_update_request'),
            (False,1,None,True,'unsupported_update_request'),
            (False,0,None,False,'update_not_available')]:
            self.entity._installing,self.entity.supported_features=installing,features
            with self.assertRaises(HAError) as caught:
                await self.scope['async_install'](self.entity,version,backup)
            self.assertEqual(caught.exception.translation_key,key)
        self.installer.assert_not_awaited()

    async def test_translated_failure_keeps_structured_context_and_releases_install_flag(self):
        for error,key in [(self.ModbusError('private URL', exception_code=2,address=46001,function=16),'firmware_update_failed'),
                          (self.Timeout('private URL', target_version=53,last_download_status=3),'firmware_update_timeout')]:
            self.installer.side_effect=error
            with self.assertRaises(HAError) as caught:
                await self.scope['async_install'](self.entity,None,False)
            self.assertEqual(caught.exception.translation_key,key)
            self.assertIsNone(caught.exception.__cause__)
            self.assertTrue(caught.exception.__suppress_context__)
            self.assertFalse(self.entity._installing)
            self.assertFalse(self.entity._attr_in_progress)
            self.assertEqual(self.entity.coordinator.firmware_update_error['address'],getattr(error,'address',None))
            self.assertEqual(self.entity.coordinator.firmware_update_error['last_download_status'],getattr(error,'last_download_status',None))
        self.assertEqual(self.installer.await_count,2)  # Exactly once per explicit attempt.

    async def test_success_uses_reported_version_and_does_not_repeat_install(self):
        await self.scope['async_install'](self.entity,None,False)
        self.installer.assert_awaited_once()
        self.assertEqual(self.entity.coordinator.data['hub']['firmware_version'],53)
        self.assertIsNone(self.entity.coordinator.firmware_update_error)
        self.assertFalse(self.entity._installing)
