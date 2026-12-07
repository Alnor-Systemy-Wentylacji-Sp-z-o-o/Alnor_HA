"""Guard the boundary between protocol implementation and the HA adapter."""
import ast
from pathlib import Path
import unittest

from pyalnor import const, modes
from pyalnor.decoding import decode_firmware_version
from pyalnor.discovery import tcp_port_open

ROOT = Path(__file__).resolve().parents[2] / "custom_components/alnor_brdg_discovery"


class BoundaryRules(unittest.TestCase):
    def test_protocol_constants_are_imported_not_redefined(self):
        tree = ast.parse((ROOT / 'const.py').read_text(encoding='utf-8'))
        shared = {name for name in vars(const) if name.isupper()}
        for node in tree.body:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
            self.assertFalse(shared & {t.id for t in targets if isinstance(t, ast.Name)})
        imported = {a.name for n in tree.body if isinstance(n, ast.ImportFrom) and n.module == 'pyalnor.const' for a in n.names}
        self.assertEqual(shared, imported)

    def test_protocol_maps_not_copied_into_entities(self):
        shared = {'MODE_TO_VALUE', 'VALUE_TO_MODE', 'BYPASS_TO_VALUE', 'VALUE_TO_BYPASS',
                  'MODE_STATES', 'ERROR_STATES', 'BINDING_STATES'}
        for filename in ('fan.py', 'select.py', 'sensor.py'):
            tree = ast.parse((ROOT / filename).read_text(encoding='utf-8'))
            for node in tree.body:
                if isinstance(node, ast.Assign):
                    self.assertFalse(shared & {t.id for t in node.targets if isinstance(t, ast.Name)}, filename)

    def test_transport_stays_out_of_integration(self):
        for path in ROOT.glob('*.py'):
            tree = ast.parse(path.read_text(encoding='utf-8'))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    self.assertNotIn(node.func.attr, {'open_connection', 'read_batch', 'read_setting_by_tag', 'write_setting_by_tag'}, path.name)
                    if isinstance(node.func.value, ast.Name) and node.func.value.id == 'struct':
                        self.fail(f'Protocol packing/decoding in {path.name}')

