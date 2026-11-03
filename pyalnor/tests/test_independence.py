import ast
import pathlib
import sys
import unittest

class BoundaryTests(unittest.TestCase):
    def test_library_is_independent(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        for path in root.glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.ImportFrom):
                    self.assertLessEqual(node.level, 1, path.name)
                    self.assertFalse((node.module or "").startswith("homeassistant"))
                elif isinstance(node, ast.Import):
                    self.assertFalse(any(n.name.startswith("homeassistant") for n in node.names))
        self.assertNotIn("homeassistant", sys.modules)
