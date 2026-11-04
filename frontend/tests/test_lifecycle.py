"""Bundled frontend lifecycle contracts with minimal HA API doubles, not full HA tests."""
import asyncio
import importlib.util
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

COMPONENT = Path(__file__).resolve().parents[1]

class LifecycleTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        names = ["homeassistant", "homeassistant.components", "homeassistant.components.frontend",
                 "homeassistant.components.http", "homeassistant.components.panel_custom", "homeassistant.config_entries", "homeassistant.core"]
        modules = {name: ModuleType(name) for name in names}
        self.register = modules["homeassistant.components.panel_custom"].async_register_panel = AsyncMock()
        modules["homeassistant.components"].panel_custom = modules["homeassistant.components.panel_custom"]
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
        self.assertTrue(await self.ui.async_setup_frontend(self.hass))
        panels = [call.kwargs for call in self.register.call_args_list]
        self.assertEqual([panel['frontend_url_path'] for panel in panels], ['alnor-binding', 'alnor-ventilation'])
        self.assertTrue(panels[0]['require_admin'])
        self.assertIsNone(panels[0]['sidebar_title'])
        self.assertFalse(panels[1]['require_admin'])
        self.assertEqual(panels[1]['sidebar_title'], 'Alnor wentylacja')
        self.assertEqual(self.add_js.call_count, 2)
        self.assertEqual(self.register.await_count, 2)
        self.assertEqual(panels[0]['webcomponent_name'], 'alnor-binding-panel')
        self.assertIn('/alnor_frontend_static/alnor-binding-panel.js?', panels[0]['module_url'])
        self.assertTrue(await self.ui.async_setup_frontend(self.hass))
        self.assertTrue(await self.ui.async_unload_frontend(self.hass))
        self.assertEqual(self.remove.call_count, 2)
        self.assertEqual(self.remove_js.call_count, 2)
        self.assertNotIn('alnor_frontend', self.hass.data)
        self.assertTrue(await self.ui.async_setup_frontend(self.hass))
        self.hass.http.async_register_static_paths.assert_awaited_once()
        self.assertEqual(self.register.call_count, 4)

    async def test_panels_without_prototype_extensions(self):
        self.assertTrue(await self.ui.async_setup_frontend(self.hass, enable_extensions=False))
        self.assertEqual(self.register.call_count, 2)
        self.add_js.assert_not_called()
        await self.ui.async_unload_frontend(self.hass)
        self.remove_js.assert_not_called()

    async def test_registration_failure_rolls_back_only_owned_panels(self):
        self.register.side_effect = [None, ValueError('another panel owns this URL')]
        with self.assertRaises(ValueError):
            await self.ui.async_setup_frontend(self.hass)
        self.remove.assert_called_once_with(self.hass, 'alnor-binding')
        self.assertNotIn('alnor_frontend', self.hass.data)
        self.add_js.assert_not_called()

    async def test_script_failure_rolls_back_all_registered_resources(self):
        self.add_js.side_effect = [None, RuntimeError('registration failed')]
        with self.assertRaises(RuntimeError):
            await self.ui.async_setup_frontend(self.hass)
        self.assertEqual(self.remove.call_count, 2)
        self.remove_js.assert_called_once()
        self.assertNotIn('alnor_frontend', self.hass.data)

    async def test_static_failure_can_retry_and_unload_is_idempotent(self):
        self.hass.http.async_register_static_paths.side_effect = OSError('filesystem')
        with self.assertRaises(OSError):
            await self.ui.async_setup_frontend(self.hass)
        self.assertEqual(self.hass.data, {})
        self.register.assert_not_called()
        self.assertTrue(await self.ui.async_unload_frontend(self.hass))
