"""Regression tests for Automatic Gate timeout selection.

Run with: python -m unittest discover -s tests -p test_gate_timeout_selection.py
Requires Jinja2 and PyYAML. The HA template engine can return tiny floating-point
results as strings in scientific notation; represent that boundary explicitly.
"""
import unittest
from pathlib import Path

import yaml
from jinja2 import Environment, StrictUndefined


BLUEPRINT = (
    Path(__file__).resolve().parents[1]
    / "Blueprints" / "Automatic-Gate" / "automatic-gate.yaml"
)
MAX_INT = 2147483647
CASES = (
    ({"first": MAX_INT, "second": "1.2e-05", "third": MAX_INT}, "second", 0.000012),
    ({"first": "-1.2e-05", "second": 5, "third": 180}, "first", 0),
    ({"first": 10, "second": 10, "third": 180}, "first", 10),
    ({"first": "unknown", "second": 5, "third": 180}, "second", 5),
    ({"first": MAX_INT, "second": MAX_INT, "third": MAX_INT}, "first", MAX_INT),
    ({"first": "12.5", "second": 30, "third": 180}, "first", 12.5),
)


def timeout_blocks(node):
    if isinstance(node, dict):
        variables = node.get("variables")
        if isinstance(variables, dict) and {"timeouts", "timeout_type"} <= variables.keys():
            yield variables
        for value in node.values():
            yield from timeout_blocks(value)
    elif isinstance(node, list):
        for value in node:
            yield from timeout_blocks(value)


class TimeoutSelectionTests(unittest.TestCase):
    def test_arrival_and_closing_templates(self):
        # BaseLoader resolves YAML anchors and reads HA's !input tags as scalars.
        blueprint = yaml.load(BLUEPRINT.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        blocks = list(timeout_blocks(blueprint["actions"]))
        self.assertEqual(len(blocks), 2)
        for name in ("timeout", "trigger_timeout"):
            self.assertEqual(sum(name in block for block in blocks), 1)
        env = Environment(undefined=StrictUndefined)
        env.globals["max"] = max
        for name in ("timeout", "trigger_timeout"):
            block = next(block for block in blocks if name in block)
            select = env.from_string(block["timeout_type"])
            wait = env.from_string(block[name])
            for timeouts, expected_key, expected_seconds in CASES:
                with self.subTest(block=name, timeouts=timeouts):
                    variables = {"timeouts": timeouts, "MAX_INT": MAX_INT}
                    key = select.render(**variables).strip()
                    self.assertEqual(key, expected_key)
                    seconds = float(wait.render(**variables, timeout_type=key))
                    self.assertAlmostEqual(seconds, expected_seconds)


if __name__ == "__main__":
    unittest.main()
