import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent_preflight.cli import main
from agent_preflight.core import FAIL, PASS, WARN, run_preflight


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_env_fails(self):
        report = run_preflight(
            {"task": "t", "git": False, "min_free_disk_gb": 0, "env": ["DEFINITELY_NOT_SET_XYZ"]},
            self.base,
        )
        self.assertEqual(report.verdict, "NO-GO")
        self.assertEqual(report.exit_code, 1)

    def test_present_env_passes_without_leaking_value(self):
        os.environ["PREFLIGHT_TEST_TOKEN"] = "super-secret-value"
        try:
            report = run_preflight(
                {"task": "t", "git": False, "min_free_disk_gb": 0, "env": ["PREFLIGHT_TEST_TOKEN"]},
                self.base,
            )
        finally:
            del os.environ["PREFLIGHT_TEST_TOKEN"]
        self.assertEqual(report.verdict, "GO")
        self.assertNotIn("super-secret-value", json.dumps(report.as_dict()))

    def test_budget_over_limit_fails(self):
        report = run_preflight(
            {"task": "t", "git": False, "min_free_disk_gb": 0,
             "estimate": {"estimated_cost_usd": 9, "max_cost_usd": 5}},
            self.base,
        )
        self.assertEqual(report.verdict, "NO-GO")

    def test_blast_radius_warns(self):
        report = run_preflight(
            {"task": "t", "git": False, "min_free_disk_gb": 0,
             "blast_radius": {"spends_money": True}},
            self.base,
        )
        self.assertEqual(report.verdict, "GO WITH WARNINGS")
        self.assertTrue(any(c.status == WARN for c in report.checks))

    def test_missing_path_and_command_fail(self):
        report = run_preflight(
            {"task": "t", "git": False, "min_free_disk_gb": 0, "paths": ["nope.txt"],
             "commands": ["definitely-not-a-command-xyz"]},
            self.base,
        )
        statuses = {c.name: c.status for c in report.checks}
        self.assertEqual(statuses["path nope.txt"], FAIL)
        self.assertEqual(statuses["command definitely-not-a-command-xyz"], FAIL)

    def test_disk_pass(self):
        report = run_preflight(
            {"task": "t", "git": False, "min_free_disk_gb": 0, "min_free_disk_gb": 0.001}, self.base)
        disk = [c for c in report.checks if c.name == "disk"][0]
        self.assertEqual(disk.status, PASS)

    def test_cli_init_and_check(self):
        config = self.base / ".agent-preflight.json"
        self.assertEqual(main(["init", "-c", str(config)]), 0)
        self.assertTrue(config.exists())
        self.assertEqual(main(["init", "-c", str(config)]), 2)
        data = json.loads(config.read_text())
        data["commands"] = []
        data["min_free_memory_mb"] = 1
        data["min_free_disk_gb"] = 0
        config.write_text(json.dumps(data))
        self.assertEqual(main(["check", "-c", str(config), "--json"]), 0)


if __name__ == "__main__":
    unittest.main()
