import copy
import json
from pathlib import Path
import unittest

from bsa import residential_duty as duty, residential_geometry as geometry
from bsa.residential_design import number

ROOT = Path(__file__).resolve().parents[1]


class DutyTests(unittest.TestCase):
    def setUp(self):
        self.order = json.loads(
            (ROOT / "benchmarks/residential/order.json").read_text()
        )
        self.order.update(transfer_to={"09A": "09"}, plant="01", return_room="09")
        rows = [
            ("09", "Bedroom", 33),
            ("09A", "Closet", 2),
            ("01", "Closet", 6),
            ("10", "Bathroom", 9),
        ]
        self.floor = dict(
            schema="bsa.air-survey/1",
            model_sha256=self.order["building_sha256"],
            level="L1",
            rooms=[dict(uid=u, number=u, name=n, area_m2=a) for u, n, a in rows],
            recognized=[dict(uid=u, recognized_area_m2=a) for u, n, a in rows],
        )

    def test_classification_transfer_rounding_and_revision(self):
        loads, terms = duty.room_loads(self.floor, self.order)
        self.assertEqual(sum(p.get("kw", 0) for p in loads), 1.568)
        self.assertEqual([p["l_s"] for p in terms], [30, 30, 29])
        after = duty.change(terms, self.order["revision"])
        self.assertEqual([p["l_s"] for p in after], [35, 30, 29])
        self.assertEqual(terms[0]["l_s"], 30)

    def test_single_public_section_identity(self):
        from bsa import section_duty

        self.assertIs(duty.rectangular_area, section_duty.rectangular_area)
        self.assertIs(duty.velocity, section_duty.velocity)

    def test_no_guessed_use_or_floor(self):
        for k, v in (("level", "L2"), ("model_sha256", "wrong"), ("recognized", [])):
            with self.assertRaises(ValueError):
                duty.room_loads(dict(self.floor, **{k: v}), self.order)
        self.floor["rooms"][0]["name"] = "Closet Bedroom"
        with self.assertRaisesRegex(ValueError, "Confirm"):
            duty.room_loads(self.floor, self.order)

    def test_capacity_checked_in_both_phases(self):
        _, terms = duty.room_loads(self.floor, self.order)
        model = dict(
            family=self.order["family"],
            flow_l_s=90,
            esp_pa=101,
            ports={
                "SupplyAir": dict(axis=[0, 0, 304.8], size=[200, 200]),
                "ReturnAir": dict(axis=[0, -304.8, 0]),
            },
        )
        self.floor["equipment"] = [
            dict(model, type="1"),
            dict(model, type="2", flow_l_s=95),
        ]
        self.assertEqual(duty.select(self.floor, self.order, terms)["type"], "2")
        self.order["revision"]["extra_l_s"] = 15
        with self.assertRaisesRegex(ValueError, "effective velocity"):
            duty.select(self.floor, self.order, terms)

    def test_concave_room_and_void(self):
        from shapely import Point

        loops = [
            [(0, 0), (3000, 0), (3000, 2000), (2000, 2000), (2000, 3000), (0, 3000)],
            [(100, 100), (600, 100), (600, 600), (100, 600)],
        ]
        room = dict(number="C", loops_mm=loops[::-1], area_m2=7.75)
        poly = geometry.shapes({"rooms": [room]})["C"]
        self.assertFalse(poly.covers(Point(200, 200)))
        self.assertFalse(poly.covers(Point(2700, 2800)))
        self.assertTrue(poly.covers(Point(1200, 1800)))

    def test_tampered_options_or_same_total_wrong_distribution_rejected(self):
        terms = duty.room_loads(self.floor, self.order)[1]
        swapped = copy.deepcopy(terms)
        swapped[0]["l_s"] += 1
        swapped[2]["l_s"] -= 1
        with self.assertRaisesRegex(ValueError, "allocation"):
            geometry.Layout.__new__(geometry.Layout).feasible(
                {"outlets": swapped}, terms
            )
        for x in (float("nan"), True, "1", 1e99):
            with self.assertRaises(ValueError):
                number(x)
