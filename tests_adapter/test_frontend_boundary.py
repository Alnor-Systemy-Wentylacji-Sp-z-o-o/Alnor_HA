"""Keep optional UI out of the device integration and protocol package."""
import ast
import json
from pathlib import Path
import unittest
ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "frontend" / "custom_components" / "alnor_frontend"

class FrontendBoundaryTests(unittest.TestCase):
    def test_backend_has_no_frontend_registration_or_navigation(self):
        manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
        self.assertNotIn('frontend', manifest.get('dependencies', []))
        self.assertFalse((ROOT / "frontend.py").exists())
        for path in ROOT.glob('*.py'):
            source = path.read_text(encoding="utf-8")
            self.assertNotIn('alnor-binding', source, path.name)
            self.assertNotIn('alnor_mode_controls', source, path.name)
            for node in ast.walk(ast.parse(source)):
                if isinstance(node, ast.ImportFrom):
                    self.assertNotIn(node.module, ('frontend', 'homeassistant.components.frontend'), path.name)

    def test_companion_has_own_manifest_assets_and_no_backend_imports(self):
        manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest['domain'], 'alnor_frontend')
        for path in COMPONENT.glob('*.py'):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.ImportFrom):
                    self.assertLessEqual(node.level, 1)
                    self.assertFalse((node.module or '').startswith(('pyalnor', 'custom_components.alnor_brdg_discovery')))
        for name in ('alnor-binding-panel', 'alnor-ventilation-panel', 'alnor-fan-controls', 'alnor-device-config'):
            self.assertTrue((COMPONENT / 'frontend' / (name + '.js')).is_file())
        for image in ('Rekuperator.gif', 'CO2_Nadtynkowy.gif', 'CO2_Nadtynkowy_2.gif', 'slimair.png'):
            self.assertTrue((COMPONENT / 'frontend' / 'images' / image).is_file())
