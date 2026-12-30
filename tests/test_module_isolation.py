"""Run engineering leaves in fresh processes with no CAD, BIM or drawing SDKs."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from textwrap import dedent

ROOT = Path(__file__).resolve().parents[1]

HARNESS = """\
import sys, json
sys.path.insert(0, sys.argv[1])
forbidden = {
    "bpy", "ifcopenshell", "openstudio", "rhino3dm", "win32com", "pythoncom",
    "pyrevit", "ezdxf", "reportlab", "fitz", "pypdf", "mcp",
}
attempts = []

class NoHost:
    def find_spec(self, fullname, path, target=None):
        if fullname.partition(".")[0] in forbidden:
            attempts.append(fullname)
            raise ImportError("No host in this process: " + fullname)

sys.meta_path.insert(0, NoHost())
"""
RESULT = """
print(json.dumps(dict(
    attempted=attempts,
    loaded=sorted(forbidden.intersection(sys.modules)),
    modules=sorted(k[4:] for k in sys.modules if k.startswith("bsa.")),
    result=result,
), allow_nan=False))
"""


def isolated(code, allowed, *, stdlib=False):
    cmd = [sys.executable, "-I", "-B"]
    if stdlib:
        cmd.append("-S")
    proc = subprocess.run(
        [*cmd, "-c", HARNESS + dedent(code) + RESULT, str(ROOT / "src")],
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if proc.returncode:
        raise AssertionError(proc.stderr or proc.stdout)
    data = json.loads(proc.stdout)
    unexpected = sorted(set(data["modules"]) - set(allowed))
    if unexpected or data["attempted"] or data["loaded"]:
        raise AssertionError(
            f"Outside engineering boundary {unexpected}, attempted {data['attempted']}, loaded {data['loaded']}"
        )
    return data["result"]


class HostFreeTests(unittest.TestCase):
    def test_sloped_drain_uses_measured_exterior_and_keeps_approval_open(self):
        actual = isolated(
            """
            from bsa.plant import routed_sleeves
            import shapely as sh
            building = dict(z=0, h=3, floor="L")
            face = dict(mark="W", wall="surveyed", role="exposed", opposite="EXTERNAL")
            wall = dict(**building, id="W", guid="surveyed", p=sh.box(-.2,0,0,6), kind="WALL", category="wall")
            room = dict(**building, key="Q", p=sh.box(0,0,4,5), exposure=dict(faces=[face]))
            line = dict(start=[3,2,2.45], end=[-1,2,2.40], service="C", od_mm=32, insulation_mm=6, a="U", b="end")
            policy = dict(clearance_m=.02, free_m=2.1, opening_head_m=.05, opening_margin_m=.035)
            allowed = routed_sleeves.permissions(
                {"U":{"drain":dict(passage=dict(room="Q",wall_guid="surveyed"), C=dict(mark="C"))}},
                {"Q":room},
            )
            result, = routed_sleeves.review(dict(nodes={},ducts={}), {}, {"C":line}, [wall], policy, allowed)
            """,
            {
                "plant",
                "plant.routed_sleeves",
                "plant.passage_geometry",
                "plant.interference",
                "plant.segment",
                "plant.route_geometry",
                "plant.sleeve_geometry",
                "plant.wall_geometry",
            },
        )
        self.assertEqual(actual["guid"], "surveyed")
        self.assertEqual(actual["approval"], "required")
        self.assertEqual(actual["envelope_mm"], 48)
        self.assertAlmostEqual(actual["opening_m"], 0.121)
        self.assertAlmostEqual(actual["centre_m"][2], 2.45 - 3.1 * 0.0125)

    def test_rectangular_section_from_standard_library_only(self):
        result = isolated(
            """
            from bsa import section_duty
            area = section_duty.rectangular_area(.4, .25)
            result = section_duty.velocity(.45, area)
            """,
            {"section_duty"},
            stdlib=True,
        )
        self.assertAlmostEqual(result, 4.5)
