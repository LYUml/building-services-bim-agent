"""Synthetic floor records exercise the public planning and drawing boundaries."""
import argparse
from contextlib import redirect_stdout
from importlib.util import find_spec
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from bsa import coordination_tools, floor_branches, floor_network_check, mcp_worker, modules
from bsa.floor_branch_layout import layout, scheduled_rooms
from bsa.source_refs import file_hash


class FloorBranches(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.enterContext(patch.dict(os.environ, BSA_PROJECT_ROOT=str(self.root)))
        self.model = self.root / "test.rvt"
        self.model.write_bytes(b"synthetic model identifier")
        self.link = self.root / "link.rvt"
        self.link.write_bytes(b"synthetic architecture identifier")
        ring = [[0, 0, 1000], [6000, 0, 1000], [6000, 4000, 1000], [0, 4000, 1000]]
        self.room = dict(number="010", uid="sales", area_m2=24, height_mm=3000, loops_mm=[ring])
        self.ceiling = dict(id=20, loops_mm=[[[x, y, 3500] for x, y, _ in ring]])
        self.source = dict(schema="bsa.native-floor/1", document=str(self.model), elements=[],
                           model_sha256=file_hash(self.model), link_sha256=file_hash(self.link),
                           architecture=dict(rooms=[self.room], ceilings=[self.ceiling]))
        self.family = dict(level_id=2, system_duct_id=3, type_ids={}, plenum_centre_above_ceiling_mm=300)
        self.inventory = self.save("inventory.json", self.source)
        self.mapping = self.save("family.json", self.family)
        self.brief = self.save("brief.json", dict(room_duties_l_s={"010": [45, 55]}))

    def save(self, name, data):
        path = self.root / name
        floor_branches.write(path, data)
        return path

    @unittest.skipUnless(all(find_spec(p) for p in ("shapely", "scipy", "numpy", "networkx")), "rooms extra")
    def test_cli_recognises_and_verifies_the_scheduled_room(self):
        out = self.root / "plan"
        parser = argparse.ArgumentParser()
        coordination_tools.configure(parser.add_subparsers())
        paths = [self.inventory, self.model, self.brief, self.mapping]
        args = parser.parse_args(["coordination", "floor-plan", *map(str, paths), "--out", str(out)])
        with redirect_stdout(StringIO()) as stdout, patch.object(modules, "verify_result", wraps=modules.verify_result) as verify:
            self.assertEqual(coordination_tools.dispatch(args), 0)
        verify.assert_called_once_with(out / "room-010/recognition/result.json")
        plan = floor_branches.read(out / "plan.json")
        self.assertEqual(json.loads(stdout.getvalue()), plan)
        self.assertEqual([plan[k + "_sha256"] for k in ("inventory", "model", "brief", "mapping")],
                         list(map(file_hash, paths)))
        branch, = plan["branches"]
        self.assertEqual((branch["room_uid"], branch["ceiling_id"], branch["area_m2"]), ("sales", 20, 24))
        self.assertEqual(branch["vav_mm"], [800, 2000, 3800])
        self.assertEqual(branch["terminals"], [
            dict(tag="SA-010-1", xy_mm=[2520, 3040], flow_l_s=45),
            dict(tag="SA-010-2", xy_mm=[4560, 960], flow_l_s=55),
        ])

    def test_worker_routes_and_failed_result_verification(self):
        self.assertIs(mcp_worker.resolve("bsa.floor_branches.plan"), floor_branches.plan)
        self.assertIs(mcp_worker.resolve("bsa.floor_network_check.check"), floor_network_check.check)
        request = self.save("ifc.json", dict(capability="spatial.ifc-room-recognition"))
        provider = "moosas.ifc-room-recognition"
        out = self.root / "rooms"
        with patch.object(modules, "run") as run, patch.object(modules, "verify_result", side_effect=ValueError("changed")):
            with self.assertRaisesRegex(ValueError, "changed"):
                mcp_worker.resolve("bsa.coordination_tools.rooms")(request, out, upstream="pinned", disabled=[provider])
        run.assert_called_once_with(request, provider, out, runtime={"upstream": "pinned", "deps": None}, disabled=True)
        self.model.write_bytes(b"replaced model")
        with self.assertRaisesRegex(ValueError, "Working model changed"):
            floor_branches.plan(self.inventory, self.model, self.brief, self.mapping, out)
        self.assertFalse(out.exists())

    @unittest.skipUnless(find_spec("shapely"), "rooms extra")
    def test_rejects_bad_duties_area_ceiling_and_proposals(self):
        with self.assertRaisesRegex(ValueError, "positive terminal duties"):
            list(scheduled_rooms(self.source["architecture"], {"010": [45, True]}))
        with self.assertRaisesRegex(ValueError, "Native area"):
            floor_branches.recognise(dict(self.room, area_m2=25), self.root / "bad", None, None)
        geometry = dict(boundary_vertices=[[0, 0], [6, 0], [6, 4], [0, 4]], floor_area_m2=24)
        args = self.source, self.room, geometry, [45, 55], self.family
        points = [[800, 1800, 3800], [2600, 3000, 3500], [4400, 960, 3500]]
        branch, bounds = layout(*args, points)
        self.assertEqual(bounds, (0, 0, 6000, 4000))
        self.assertEqual([t["xy_mm"] for t in branch["terminals"]], [p[:2] for p in points[1:]])
        for point, reason in (([800, 1800, 3700], "elevations"), ([7000, 1800, 3800], "outside")):
            with self.assertRaisesRegex(ValueError, reason):
                layout(*args, [point, *points[1:]])
        self.ceiling["loops_mm"][0][1][2] += 1
        with self.assertRaisesRegex(ValueError, "level linked ceiling"):
            layout(*args, None)

    def test_capture_requires_the_matching_reopened_rvt_and_link(self):
        info = dict(application="test", model_sha256=file_hash(self.model), link_sha256=file_hash(self.link))
        record = dict(info, schema="bsa.air-design-observation/1", action="inspect", model_modified=False)
        reopened = self.save("reopened.json", record)
        self.save("capture.json", dict(info, schema="bsa.air-design-capture/1", model=self.model.name,
                  link=self.link.name, saved_closed_reopened=True, revit_exit_code=0, observed_sha256=file_hash(reopened)))
        args = self.inventory, reopened, self.brief, self.model
        with patch.object(floor_network_check, "compare", return_value={"checked": True}) as comparison:
            self.assertEqual(floor_network_check.check(*args), {"checked": True})
            self.link.write_bytes(b"changed link")
            with self.assertRaisesRegex(ValueError, "saved link differs"):
                floor_network_check.check(*args)
        comparison.assert_called_once_with(self.source, record, floor_branches.read(self.brief))

    def test_plan_rejects_inputs_replaced_while_recognising_rooms(self):
        export = self.save("export.json", {})
        placement = self.save("placement.json", {})
        binding = self.save("binding.json", dict(
            schema="bsa.floor-placement/1", coordinate_frame="revit_internal_origin", floor="L1",
            model_sha256=file_hash(self.model), link_sha256=file_hash(self.link),
            rooms={"010": {"vav": 1, "supply": [1, 2]}},
            floor_export=dict(path=export.name, sha256=file_hash(export)),
            placement=dict(path=placement.name, sha256=file_hash(placement)),
        ))
        positions = [dict(role=role, floor="L1", source_index=i, point_m=[i, 1, 3.5])
                     for role, i in (("VAV", 1), ("SupplyDiffuser", 1), ("SupplyDiffuser", 2))]
        for path in (self.inventory, self.brief, self.mapping, self.model, binding, export, placement):
            before = path.read_bytes()
            out = self.root / ("plan-" + path.name)
            with (self.subTest(path=path.name),
                  patch("bsa.revit_hvac_placement.inspect", return_value=dict(status="pass", placements=positions)),
                  patch.object(floor_branches, "recognise", side_effect=lambda *args: path.write_bytes(before + b" ")),
                  patch.object(floor_branches, "layout", return_value=({}, ())),
                  self.assertRaisesRegex(ValueError, "Floor input changed")):
                floor_branches.plan(self.inventory, self.model, self.brief, self.mapping, out, placement_input=binding)
            path.write_bytes(before)
            self.assertFalse((out / "plan.json").exists())

    @unittest.skipUnless(find_spec("ezdxf"), "CAD extra")
    def test_sheet_rejects_edited_inputs_before_the_receipt(self):
        from bsa import floor_network_sheet

        info = dict(application="test", model_sha256=file_hash(self.model), link_sha256=file_hash(self.link))
        record = dict(info, schema="bsa.air-design-observation/1", action="inspect", model_modified=False)
        reopened = self.save("reopened.json", record)
        capture = self.save("capture.json", dict(info, schema="bsa.air-design-capture/1", model=self.model.name,
                            link=self.link.name, saved_closed_reopened=True, revit_exit_code=0,
                            observed_sha256=file_hash(reopened)))
        for path in (self.inventory, self.brief, self.model, self.link, capture):
            before = path.read_bytes()
            out = self.root / ("sheet-" + path.name)
            with (self.subTest(path=path.name),
                  patch.object(floor_network_check, "compare", return_value={}),
                  patch.object(floor_network_sheet, "recipe", return_value={}),
                  patch.object(floor_network_sheet.drawing_document, "run", side_effect=lambda *a, **k: path.write_bytes(before + b" ")),
                  self.assertRaisesRegex(ValueError, "Floor input changed")):
                floor_network_sheet.run(self.inventory, reopened, self.brief, self.model, out)
            path.write_bytes(before)
            self.assertFalse((out / "floor-sheet.json").exists())

    @unittest.skipUnless(find_spec("ezdxf"), "CAD extra")
    def test_sheet_does_not_bind_a_replaced_readback_to_an_earlier_comparison(self):
        from bsa import floor_network_sheet

        reopened = self.save("reopened.json", self.source)
        out = self.root / "issue"
        issue = mcp_worker.resolve("bsa.floor_network_sheet.run")

        def replace_record(*args, **kwargs):
            self.save("reopened.json", dict(self.source, elements=[{"id": 42}]))
            return {}

        with (patch.object(floor_network_check, "compare", return_value={}) as comparison,
              patch.object(floor_network_sheet, "recipe", return_value={}) as recipe,
              patch.object(floor_network_sheet.drawing_document, "run", side_effect=replace_record)):
            with self.assertRaisesRegex(ValueError, "Native readback changed"):
                issue(self.inventory, reopened, self.brief, self.model, out)
        self.assertIs(comparison.call_args.args[1], recipe.call_args.args[0])
        self.assertFalse((out / "floor-sheet.json").exists())
