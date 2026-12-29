"""Air-duty decisions are reusable without the native model or workflow stack."""

from pathlib import Path
import subprocess
import sys
import unittest

from bsa import air_checks


class AirChecks(unittest.TestCase):
    def test_standalone_without_site_packages(self):
        source = Path(__file__).resolve().parents[1] / "src"
        code = """
import sys
sys.path.insert(0, sys.argv[1])
from bsa.air_checks import duty_findings, status
assert status(duty_findings({"A": 12}, {"A": 12}, 12, 0)) == "pass"
loaded = {m for m in sys.modules if m.startswith("bsa.")}
assert loaded == {"bsa.air_checks"}, loaded
"""
        subprocess.run([sys.executable, "-I", "-S", "-B", "-c", code, str(source)], check=True)

    def test_offsetting_errors_fail_both_terminals(self):
        rows = air_checks.duty_findings({"B": 40, "A": 60}, {"A": 40, "B": 60}, 100, 0.5)
        self.assertEqual(
            [(r["check"], r["components"], r["status"]) for r in rows],
            [
                ("terminal_duty", ["B"], "fail"),
                ("terminal_duty", ["A"], "fail"),
                ("terminal_sum", ["B", "A"], "pass"),
                ("supply_discharge", ["B", "A"], "pass"),
            ],
        )
        self.assertEqual(air_checks.status(rows), "fail")

    def test_missing_or_invalid_readings_keep_design_values(self):
        for measured in ({}, {"A": None}, {"A": True}, {"A": float("inf")}, {"A": float("nan")}):
            with self.subTest(measured=measured):
                rows = air_checks.duty_findings({"A": 1}, measured, 1, 0)
                self.assertEqual([r["status"] for r in rows], ["pending", "pending", "pass"])
                self.assertEqual(rows[1]["evidence"], {"design_l_s": 1, "observed_l_s": None})
                self.assertEqual(air_checks.status(rows), "pending")
        self.assertEqual(air_checks.status([]), "pending")

    def test_shared_discharge_preserves_room_sum_and_tolerance(self):
        rows = air_checks.duty_findings(
            {"A": 40}, {"A": 40.5, "B": 60}, 99.5, 0.5, discharge_targets=[40, 60]
        )
        self.assertEqual(rows[1]["evidence"], {"design_l_s": 40, "observed_l_s": 40.5})
        self.assertEqual(rows[2]["evidence"], {"design_l_s": 100, "observed_l_s": 99.5})
        self.assertEqual(air_checks.status(rows), "pass")

    def test_existing_review_and_path_imports_share_checks(self):
        from bsa import air_design_paths, air_design_review

        for name in ("finding", "finite"):
            self.assertIs(getattr(air_design_paths, name), getattr(air_checks, name))
        for name in ("finding", "finite", "status", "duty_findings"):
            self.assertIs(getattr(air_design_review, name), getattr(air_checks, name))
