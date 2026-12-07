"""Options form serialization using the same serializer as HA's HTTP flow API."""
import ast
import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any
import unittest
from urllib.parse import urlparse
import voluptuous as vol
import voluptuous_serialize
from scripts.test_support import integration_constants

ROOT=Path(__file__).resolve().parents[2] / "custom_components/alnor_brdg_discovery"

class OptionsBase:
    def async_show_form(self, **kwargs):
        return {'type':'form',**kwargs}
    def async_create_entry(self, **kwargs):
        return {'type':'create_entry',**kwargs}

class OptionsFlowTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tree=ast.parse((ROOT/'config_flow.py').read_text(encoding='utf-8'))
        nodes=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in ('_optional_http_url','AlnorOptionsFlow')]
        scope={**integration_constants(),'Any':Any,'FlowResult':dict,'urlparse':urlparse,'vol':vol,
               'config_entries':SimpleNamespace(OptionsFlow=OptionsBase)}
        exec(compile(ast.Module(body=nodes,type_ignores=[]),'config_flow.py','exec'),scope)
        self.flow=scope['AlnorOptionsFlow']()
        self.flow.config_entry=SimpleNamespace(options={})

    async def test_default_form_can_be_serialized_for_browser(self):
        result=await self.flow.async_step_init()
        fields=voluptuous_serialize.convert(result['data_schema'])
        self.assertEqual({field['name'] for field in fields},
            {'scan_interval','recovery_failure_threshold','recovery_cooldown_seconds','firmware_manifest_url'})
        self.assertEqual(next(f for f in fields if f['name']=='firmware_manifest_url')['type'],'string')

    async def test_existing_options_populate_form_without_network_requests(self):
        values={'scan_interval':60,'recovery_failure_threshold':5,'recovery_cooldown_seconds':120,
                'firmware_manifest_url':'https://example.com/releases'}
        self.flow.config_entry.options=values
        result=await self.flow.async_step_init()
        self.assertEqual(result['data_schema']({}),values)
        voluptuous_serialize.convert(result['data_schema'])

    async def test_save_normalizes_url_without_mutating_input(self):
        values={'scan_interval':30,'recovery_failure_threshold':3,'recovery_cooldown_seconds':60,
                'firmware_manifest_url':'  https://example.com/releases  '}
        result=await self.flow.async_step_init(values)
        self.assertEqual(result['type'],'create_entry')
        self.assertEqual(result['data']['firmware_manifest_url'],'https://example.com/releases')
        self.assertEqual(values['firmware_manifest_url'],'  https://example.com/releases  ')
        result=await self.flow.async_step_init({**values,'firmware_manifest_url':''})
        self.assertEqual(result['data']['firmware_manifest_url'],'')

    async def test_invalid_url_redisplays_serializable_form_with_field_error(self):
        for url in ('file:///private','ftp://example.com/file','http://[broken'):
            values={'scan_interval':45,'firmware_manifest_url':url}
            result=await self.flow.async_step_init(values)
            self.assertEqual(result['type'],'form')
            self.assertEqual(result['errors'],{'firmware_manifest_url':'invalid_firmware_url'})
            fields=voluptuous_serialize.convert(result['data_schema'])
            self.assertEqual(next(f for f in fields if f['name']=='scan_interval')['default'],45)

    async def test_numeric_bounds_still_validate(self):
        result=await self.flow.async_step_init()
        schema=result['data_schema']
        for field,value in [('scan_interval',9),('scan_interval',301),('recovery_failure_threshold',0),
                            ('recovery_failure_threshold',11),('recovery_cooldown_seconds',29),('recovery_cooldown_seconds',601)]:
            with self.assertRaises(vol.Invalid):
                schema({field:value})
