"""Keep UI implementation separate while the custom integration loads it automatically."""
import ast
import json
from pathlib import Path
import unittest
ROOT = Path(__file__).resolve().parents[2] / "custom_components/alnor_brdg_discovery"
FRONTEND = ROOT / "frontend"

class FrontendBoundaryTests(unittest.TestCase):
    def test_one_integration_loads_ui_once_during_setup(self):
        manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
        self.assertIn('frontend', manifest['dependencies'])
        source=(ROOT/'__init__.py').read_text(encoding='utf-8')
        tree=ast.parse(source)
        setup=next(n for n in tree.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='async_setup_entry')
        names=[n.func.id for n in ast.walk(setup) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name)]
        self.assertEqual(names.count('async_setup_frontend'),1)
        global_setup=next(n for n in tree.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='async_setup')
        self.assertTrue(any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name)
                            and n.func.id=='async_register_actions' for n in ast.walk(global_setup)))
        self.assertFalse((FRONTEND/'custom_components').exists())
        self.assertFalse((FRONTEND/'config_flow.py').exists())

    def test_ui_adapter_does_not_contain_device_transport(self):
        for path in FRONTEND.glob('*.py'):
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                if isinstance(node,ast.ImportFrom):
                    self.assertLessEqual(node.level,1)
                    self.assertFalse((node.module or '').startswith(('pyalnor','coordinator','modbus_client')))
        for name in ('alnor-binding-panel','alnor-ventilation-panel','alnor-fan-controls','alnor-device-config'):
            self.assertTrue((FRONTEND/'assets'/(name+'.js')).is_file())
        for image in ('2 - Reku-off.gif','3 - CO2-natynkowy.gif','5 - CO2_natynkowy.gif','slimair.png'):
            self.assertTrue((FRONTEND/'assets/images'/image).is_file())

    def test_native_device_link_opens_the_same_gateway_wizard(self):
        # Execute the actual metadata property with minimal adapter dependencies.
        tree=ast.parse((ROOT/'entity.py').read_text(encoding='utf-8'))
        hub=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='AlnorHubEntity')
        method=next(n for n in hub.body if isinstance(n,ast.FunctionDef) and n.name=='device_info')
        method.decorator_list=[]
        from types import SimpleNamespace
        from urllib.parse import quote
        scope={'DeviceInfo':dict,'DOMAIN':'alnor_brdg_discovery','CONNECTION_NETWORK_MAC':'mac','quote':quote}
        exec(compile(ast.Module(body=[method],type_ignores=[]),'entity.py','exec'),scope)
        obj=SimpleNamespace(coordinator=SimpleNamespace(gateway_identity='aa bb&cc',host='test',mac='aa:bb',data={'hub':{'firmware_version':53}}))
        info=scope['device_info'](obj)
        self.assertEqual(info['configuration_url'],'homeassistant://alnor-binding?gateway=aa%20bb%26cc')
        self.assertEqual(info['sw_version'],'53')
