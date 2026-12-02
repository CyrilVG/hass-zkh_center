import ast
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "custom_components/zkh_center"

class TranslationTests(unittest.TestCase):
    def test_options_fields(self):
        tree = ast.parse((ROOT / "config_flow.py").read_text(encoding="utf-8"))
        flow = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "ZkhOptionsFlow")
        for method, step in (("async_step_init", "init"), ("async_step_select_meter", "select_meter")):
            node = next(n for n in flow.body if isinstance(n, ast.AsyncFunctionDef) and n.name == method)
            keys = {n.args[0].value for n in ast.walk(node)
                    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                    and isinstance(n.func.value, ast.Name) and n.func.value.id == "vol"
                    and n.func.attr in {"Required", "Optional"} and n.args
                    and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str)}
            self.assertTrue(keys)
            for path in (ROOT / "strings.json", ROOT / "translations/ru.json", ROOT / "translations/en.json"):
                with self.subTest(path=path.name, step=step):
                    data = json.loads(path.read_text(encoding="utf-8"))["options"]["step"][step]["data"]
                    self.assertEqual(keys, set(data))
                    self.assertTrue(all(isinstance(v, str) and v.strip() for v in data.values()))
                    if path.name == "ru.json":
                        self.assertTrue(all(any("а" <= c.lower() <= "я" for c in v) for v in data.values()))
