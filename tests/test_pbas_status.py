"""Isolated test of pure printer-state logic and localization coverage."""
import ast
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
COMP = ROOT / "custom_components" / "airprint"
tree = ast.parse((COMP / "sensor.py").read_text())
names = {"_STATUS_REASONS", "_STATUS_OPTIONS", "_printer_status"}
selected = [
    node for node in tree.body
    if isinstance(node, ast.Assign)
    and any(isinstance(t, ast.Name) and t.id in names for t in node.targets)
    or isinstance(node, ast.FunctionDef) and node.name in names
]
namespace = {}
exec(compile(ast.Module(body=selected, type_ignores=[]), "<state logic>", "exec"), namespace)
status = namespace["_printer_status"]


class PrinterStateTests(unittest.TestCase):
    def test_states(self):
        ready = {"driver": "test.ppd", "online": True}
        cases = [
            ({}, "no_driver"),
            ({**ready, "online": False}, "offline"),
            (ready, "ready"),
            ({**ready, "jobs": 1}, "printing"),
            ({**ready, "problem": True}, "not_accepting_jobs"),
            ({**ready, "reasons": ["Unknown reason"]}, "needs_attention"),
        ]
        for reason, expected in namespace["_STATUS_REASONS"].items():
            cases.append(({**ready, "reasons": [reason]}, expected))
        cases.append(({**ready, "reasons": ["Paper low", "Paper jam"]}, "paper_jam"))
        for data, expected in cases:
            with self.subTest(data=data):
                self.assertEqual(status(data), expected)

    def test_translations(self):
        expected = set(namespace["_STATUS_OPTIONS"])
        for path in (COMP / "strings.json", COMP / "translations/en.json", COMP / "translations/cs.json"):
            with self.subTest(path=path):
                data = json.loads(path.read_text())
                self.assertEqual(set(data["entity"]["sensor"]["printer_status"]["state"]), expected)

    def test_all_python_parses(self):
        for path in COMP.glob("*.py"):
            with self.subTest(path=path):
                ast.parse(path.read_text())


if __name__ == "__main__":
    unittest.main(verbosity=2)
