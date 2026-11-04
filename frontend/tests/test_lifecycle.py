"""Companion lifecycle contracts with minimal HA API doubles, not full HA tests."""
import asyncio
import importlib.util
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

COMPONENT = Path(__file__).resolve().parents[1] / "custom_components" / "alnor_frontend"

class LifecycleTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        names = ["homeassistant", "homeassistant.components", "homeassistant.components.frontend",
                 "homeassistant.components.http", "homeassistant.config_entries", "homeassistant.core"]
        modules = {name: ModuleType(name) for name in names}
        self.register = modules["homeassistant.components.frontend"].async_register_built_in_panel = Mock()
        self.remove = modules["homeassistant.components.frontend"].async_remove_panel = Mock()
        self.add_js = modules["homeassistant.components.frontend"].add_extra_js_url = Mock()
        self.remove_js = modules["homeassistant.components.frontend"].remove_extra_js_url = Mock()
        modules["homeassistant.components.http"].StaticPathConfig = lambda *args: args
        modules["homeassistant.config_entries"].ConfigEntry = object
        modules["homeassistant.core"].HomeAssistant = object
        self.modules_patch = patch.dict(sys.modules, modules)
        self.modules_patch.start()
        self.addCleanup(self.modules_patch.stop)
        self.name = "_alnor_frontend_lifecycle"
        spec = importlib.util.spec_from_file_location(self.name, COMPONENT / "__init__.py",
                                                     submodule_search_locations=[str(COMPONENT)])
        self.ui = importlib.util.module_from_spec(spec)
        sys.modules[self.name] = self.ui
        spec.loader.exec_module(self.ui)
        self.addCleanup(lambda: [sys.modules.pop(key, None) for key in list(sys.modules)
                                if key == self.name or key.startswith(self.name + '.')])
        self.hass = SimpleNamespace(data={}, http=SimpleNamespace(async_register_static_paths=AsyncMock()))
        self.entry = SimpleNamespace(data={})

    async def test_setup_unload_reload_and_single_instance(self):
        self.assertTrue(await self.ui.async_setup_entry(self.hass, self.entry))
        panels = [call.kwargs for call in self.register.call_args_list]
        self.assertEqual([panel['frontend_url_path'] for panel in panels], ['alnor-binding', 'alnor-ventilation'])
        self.assertTrue(panels[0]['require_admin'])
        self.assertFalse(panels[0]['show_in_sidebar'])
        self.assertFalse(panels[1]['require_admin'])
        self.assertTrue(panels[1]['show_in_sidebar'])
        self.assertEqual(self.add_js.call_count, 2)
        self.assertFalse(await self.ui.async_setup_entry(self.hass, self.entry))
        self.assertTrue(await self.ui.async_unload_entry(self.hass, self.entry))
        self.assertEqual(self.remove.call_count, 2)
        self.assertEqual(self.remove_js.call_count, 2)
        self.assertNotIn('alnor_frontend', self.hass.data)
        self.assertTrue(await self.ui.async_setup_entry(self.hass, self.entry))
        self.hass.http.async_register_static_paths.assert_awaited_once()
        self.assertEqual(self.register.call_count, 4)

    async def test_panels_without_prototype_extensions(self):
        self.entry.data = {'enable_ui_extensions':False}
        self.assertTrue(await self.ui.async_setup_entry(self.hass, self.entry))
        self.assertEqual(self.register.call_count, 2)
        self.add_js.assert_not_called()
        await self.ui.async_unload_entry(self.hass, self.entry)
        self.remove_js.assert_not_called()

    async def test_registration_failure_rolls_back_only_owned_panels(self):
        self.register.side_effect = [None, ValueError('another panel owns this URL')]
        with self.assertRaises(ValueError):
            await self.ui.async_setup_entry(self.hass, self.entry)
        self.remove.assert_called_once_with(self.hass, 'alnor-binding')
        self.assertNotIn('alnor_frontend', self.hass.data)
        self.add_js.assert_not_called()

    async def test_script_failure_rolls_back_all_registered_resources(self):
        self.add_js.side_effect = [None, RuntimeError('registration failed')]
        with self.assertRaises(RuntimeError):
            await self.ui.async_setup_entry(self.hass, self.entry)
        self.assertEqual(self.remove.call_count, 2)
        self.remove_js.assert_called_once()
        self.assertNotIn('alnor_frontend', self.hass.data)

    async def test_static_failure_can_retry_and_unload_is_idempotent(self):
        self.hass.http.async_register_static_paths.side_effect = OSError('filesystem')
        with self.assertRaises(OSError):
            await self.ui.async_setup_entry(self.hass, self.entry)
        self.assertEqual(self.hass.data, {})
        self.register.assert_not_called()
        self.assertTrue(await self.ui.async_unload_entry(self.hass, self.entry))

class ConfigFlowTests(unittest.IsolatedAsyncioTestCase):
    """Use API doubles to check flow decisions; full HA flow tests are a later stage."""
    def setUp(self):
        LifecycleTests.setUp(self)
        class Flow:
            def __init_subclass__(cls, **kwargs):
                pass
            def _async_current_entries(self):
                return self.current_entries
            async def async_set_unique_id(self, value):
                self.unique_id = value
            def _abort_if_unique_id_configured(self):
                self.unique_checked = True
            def async_abort(self, **kwargs):
                return {'type':'abort', **kwargs}
            def async_show_form(self, **kwargs):
                return {'type':'form', **kwargs}
            def async_create_entry(self, **kwargs):
                return {'type':'create_entry', **kwargs}
        sys.modules['homeassistant.config_entries'].ConfigFlow = Flow
        vol = ModuleType('voluptuous')
        vol.Optional = lambda key, **kwargs: key
        vol.Schema = lambda schema: schema
        entry_flow = ModuleType('homeassistant.data_entry_flow')
        entry_flow.FlowResult = dict
        self.flow_patch = patch.dict(sys.modules, {'voluptuous':vol, 'homeassistant.data_entry_flow':entry_flow})
        self.flow_patch.start()
        self.addCleanup(self.flow_patch.stop)
        spec = importlib.util.spec_from_file_location(self.name+'.config_flow', COMPONENT/'config_flow.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.flow = module.AlnorFrontendConfigFlow()
        self.flow.current_entries = []
        self.flow.hass = SimpleNamespace(config_entries=SimpleNamespace(async_entries=Mock(return_value=[object()])))

    async def test_flow_single_instance_and_missing_backend(self):
        self.flow.current_entries = [object()]
        self.assertEqual((await self.flow.async_step_user())['reason'], 'single_instance_allowed')
        self.flow.current_entries = []
        self.flow.hass.config_entries.async_entries.return_value = []
        self.assertEqual((await self.flow.async_step_user())['reason'], 'backend_missing')

    async def test_flow_form_and_explicit_extension_choice(self):
        result = await self.flow.async_step_user()
        self.assertEqual(result['type'], 'form')
        self.assertIn('enable_ui_extensions', result['data_schema'])
        result = await self.flow.async_step_user({'enable_ui_extensions':False})
        self.assertEqual(result['type'], 'create_entry')
        self.assertEqual(result['data'], {'enable_ui_extensions':False})
        self.assertEqual(self.flow.unique_id, 'alnor_frontend')
        self.assertTrue(self.flow.unique_checked)
