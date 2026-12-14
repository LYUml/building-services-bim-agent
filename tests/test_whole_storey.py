import asyncio
import collections
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bsa import revit_storey_mcp, storey_connections, storey_schedule
from bsa._cad.duct_label import rectangular_mm
from bsa._cad.ring_area import projected_area
from bsa.drawing_upstreams import catalogue


class StoreyTests(unittest.TestCase):
    def test_runner_layout_matches_the_signed_loaders_search_path(self):
        from bsa import revit_batch
        root=Path(__file__).resolve().parents[1]
        lock=json.loads((root/"locks/pyrevit-runner-windows.json").read_text())
        runner=Path(lock["runner"])
        self.assertEqual(lock["files"][runner.as_posix()],revit_batch.RUNNER_SHA256)
        common=runner.parent.parent.parent
        self.assertIn((common/"pyRevitLabs.PyRevit.dll").as_posix(),lock["files"])
        self.assertIn((runner.parent/"pyRevitLabs.PyRevit.Runtime.2027.dll").as_posix(),lock["files"])
        with tempfile.TemporaryDirectory() as tmp:
            host=Path(tmp)
            with patch.object(revit_batch,"file_hash",return_value=revit_batch.RUNNER_SHA256):
                (host/"Revit.exe").touch()
                with self.assertRaisesRegex(ValueError,"shared assemblies"):
                    revit_batch.start(host/"job",host/"Revit.exe",host/runner,{}, "pass")
            self.assertFalse((host/"job").exists())
            (host/"native.log").write_text("System.IO.FileNotFoundException: Could not load file or assembly 'Example'.")
            with self.assertRaisesRegex(RuntimeError,"Example"):
                revit_batch.check_engine_log(host)

    def test_native_room_shaft_and_small_closet_survive_moosas_reload(self):
        from bsa import storey_rooms
        def room(key,loops,area):
            return dict(id=key,uid=str(key),number=str(key),name="Test room",height_mm=3000,area_m2=area,
                        loops_mm=[[(x,y,1800) for x,y in ring] for ring in loops])
        shaft=room(1,[[(0,0),(6000,0),(6000,5000),(0,5000)],[(1000,1000),(1600,1000),(1600,1700),(1000,1700)]],29.58)
        closet=room(2,[[(0,0),(1200,0),(1200,1600),(0,1600)]],1.92)
        niche=room(3,[[(0,0),(740,0),(0,740)]],.2738)
        from bsa.moosas.utils.constant import geom
        settings = (geom.ROOM_MIN_AREA,geom.ROOM_MIN_DIMENSION,geom.AREA_PRECISION)
        # Clearing and restoring the Windows process environment drops empty Git
        # configuration values. Only this Python room reader needs a project root.
        with tempfile.TemporaryDirectory() as tmp,patch.object(os,"environ",dict(os.environ,BSA_PROJECT_ROOT=tmp)):
            result=storey_rooms.recognise([shaft,closet,niche],Path(tmp)/"rooms")
        self.assertEqual(settings,(geom.ROOM_MIN_AREA,geom.ROOM_MIN_DIMENSION,geom.AREA_PRECISION))
        self.assertEqual([row["interior_rings"] for row in result],[1,0,0])
        for row,expected in zip(result,[29.58,1.92,.2738]):
            self.assertAlmostEqual(row["recognized_area_m2"],expected)
        surface=storey_rooms.envelope(shaft)[1]
        with self.assertRaisesRegex(ValueError,"fails to close"):
            storey_rooms.closed_voids(surface[:surface.rfind(b"f,0,")])

    def test_printed_schedule_rows_are_bound_to_member_and_position(self):
        import ezdxf
        from bsa.storey_sheet_check import schedule_cells
        drawing=ezdxf.new()
        layout=drawing.layout()
        values=["D 17","200 x 100","3.00","0.15","133.3","0.0200"]
        group={"rows":[{"cells":values}]}
        for i,value in enumerate(values):
            layout.add_mtext(value,dxfattribs={"insert":(30+30*i,60)})
        self.assertEqual(schedule_cells(layout,[group]),6)
        list(layout.query("MTEXT"))[2].dxf.insert=(90,67)
        with self.assertRaisesRegex(ValueError,"schedule differs"):schedule_cells(layout,[group])

    def test_unicode_native_drawing_and_dxf_text(self):
        import ezdxf
        from bsa.native_cad import lisp_string
        from bsa.storey_sheet_check import texts
        expression=lisp_string("C:/风管/1–2.dwg")
        self.assertTrue(expression.isascii())
        self.assertIn("(vl-list->string '(39118 31649))",expression)
        self.assertIn("(vl-list->string '(8211))",expression)
        layout=ezdxf.new().layout()
        layout.add_mtext(r"\U+2014")
        self.assertEqual(next(texts(layout))[2],"—")

    def test_office_frame_must_show_actual_issue_date_on_saved_dwg(self):
        import ezdxf
        from bsa.storey_sheet_check import office_title
        paper=ezdxf.new().layout()
        work=dict(office_title="Sales Office",issue_date="2026-12-10")
        for value in ("Sales Office","Issue Date","M04_01_2024_001","BSA","Model readback"):
            paper.add_mtext(value)
        with self.assertRaisesRegex(ValueError,"title fields"):
            office_title(paper,work)
        next(t for t in paper.query("MTEXT") if t.text=="Issue Date").text=work["issue_date"]
        self.assertEqual(office_title(paper,work),work["issue_date"])
        paper.add_mtext("01/01/1970 11:12:13 AM")
        with self.assertRaisesRegex(ValueError,"title fields"):
            office_title(paper,work)

    def test_source_manifest_and_full_review(self):
        root=Path(__file__).resolve().parents[1]
        rows=[v["source_review"] for v in catalogue() if "source_review" in v]
        self.assertEqual(collections.Counter(v["previous_boundary"] for v in rows),
                         {"external_runtime":36,"research_or_trial":31})
        self.assertEqual(len(set(r["repository"] for r in rows)),67)
        for r in rows:
            with self.subTest(repository=r["repository"]):
                self.assertRegex(r["review_revision"],r"^[a-f0-9]{40}$")
                self.assertRegex(r["implementation"]["sha256"],r"^[a-f0-9]{64}$")
                if "local_source" in r:
                    manifest=root/r["local_source"]
                    for name,sha in json.loads(manifest.read_text())["files"].items():
                        self.assertEqual(hashlib.sha256((manifest.parent/name).read_bytes()).hexdigest(),sha)

    def test_interior_label_keeps_holes_and_concave_room(self):
        try:
            from shapely.geometry import Polygon
        except ImportError:
            self.skipTest("room geometry extra")
        from bsa._cad.room_label import polylabel
        exterior=[(0,0),(12,0),(12,2),(5,2),(5,10),(0,10)]
        hole=[(1,1),(2,1),(2,2),(1,2)]
        room=Polygon(exterior,[hole])
        anchor=polylabel(room,tolerance=.01)
        self.assertTrue(room.contains(anchor))
        self.assertGreater(anchor.distance(room.boundary),2.3)
        self.assertAlmostEqual(projected_area(exterior)-projected_area(hole),room.area)
        self.assertEqual(projected_area([(x+1e9,y+1e9) for x,y in exterior]),projected_area(exterior))

    def test_parse_cad_unit_suffixes_and_reject_duties(self):
        width,height=rectangular_mm(r'{\H2;24 x 10 in}',unit="mm")
        self.assertAlmostEqual(width,609.6)
        self.assertEqual(height,254.0)
        self.assertEqual(rectangular_mm("250 mm × 10 in",unit="mm"),(250,254))
        self.assertIsNone(rectangular_mm("250 x 100 L/s",unit="mm"))

    def test_tapped_duct_uses_body_not_first_port_and_retains_zero(self):
        value=lambda x:dict(exists=x is not None,storage_type="Double",raw=x)
        row=dict(unique_id="native",element_id=9,mep=dict(connectors=[
            dict(domain="hvac",shape="round",diameter=100),dict(domain="hvac",shape="rectangular",width=609.6,height=304.8)]),
            parameters={k:value(v) for k,v in zip(("RBS_DUCT_FLOW_PARAM","RBS_CURVE_DIAMETER_PARAM",
                "RBS_CURVE_WIDTH_PARAM","RBS_CURVE_HEIGHT_PARAM"),(0,None,2,1))})
        record=storey_schedule.member(row,"Ducts")
        self.assertEqual(record["sizes_mm"],[609.6,304.8])
        self.assertEqual(storey_schedule.printed(record)[2:4],["0.00","0.00"])
        row["parameters"]["RBS_DUCT_FLOW_PARAM"]=value(None)
        self.assertEqual(storey_schedule.printed(storey_schedule.member(row,"Ducts"))[2],"N/A")

    def test_native_paging_refuses_switch_or_duplicate(self):
        model=Path("sample.rvt").resolve()
        async def exercise(path,repeat):
            calls=[]
            async def call(session,name,args):
                if name=="horizun_health":
                    return {"active_document":{"path":str(path),"is_family_document":False}}
                page=len(calls)
                calls.append(name)
                return dict(coverage_complete=True,unreadable_total=0,federated_coverage={"coverage_complete":True},
                            matched_total=2,result_set_fingerprint="same",truncated=page==0,next_cursor="1",
                            rows=[dict(unique_id="a" if repeat or page==0 else "b")])
            with patch.object(revit_storey_mcp,"call",call):
                return await revit_storey_mcp.read_pages(None,model,{})
        self.assertEqual(len(asyncio.run(exercise(model,False))),2)
        with self.assertRaisesRegex(ValueError,"exact project"):
            asyncio.run(exercise(model.with_name("wrong.rvt"),False))
        with self.assertRaisesRegex(ValueError,"Repeated"):
            asyncio.run(exercise(model,True))

    def test_connection_diff_reports_port_moves_and_preserves_link_instances(self):
        def port(idx, xyz, peers):
            return dict(id=idx, origin=xyz, domain="hvac", is_connected=bool(peers), connected_to=peers)
        def snapshot(shift, link):
            groups = {category: [] for category in revit_storey_mcp.CATEGORIES}
            groups["Rooms"] = [dict(element_id=2, unique_id="linked-room", link_instance_id=link)]
            groups["Ducts"] = [
                dict(element_id=1, unique_id="d1", mep=dict(connectors=[port(0,[0,0,0],[2])])),
                dict(element_id=2, unique_id="d2", mep=dict(connectors=[
                    port(0,[shift,0,0],[1]), port(1,[5,0,0],[20]), port(2,[9,0,0],[])]))]
            return dict(schema="bsa.revit-storey-mcp/1", coordinate_units="mm", level="A", architecture="Arch",
                        groups=groups, counts={category:len(rows) for category,rows in groups.items()})
        with tempfile.TemporaryDirectory() as temp, patch.object(storey_connections.workspace,"allowed",return_value=True):
            before, after = (Path(temp)/name for name in ("before.json","after.json"))
            before.write_text(json.dumps(snapshot(.05, 30)))
            after.write_text(json.dumps(snapshot(.25, 40)))
            result = storey_connections.compare(before,after)
        self.assertEqual(result["observed_ports"],4)
        self.assertEqual(result["changed_alignment"],[((1,0),(2,0))])
        self.assertEqual(result["moved_ports"],[(2,0)])
        self.assertEqual(result["offset_pairs"],[dict(ports=((1,0),(2,0)),distance_mm=.25)])
        self.assertEqual(result["unresolved_reference_counts"],{"open":1,"outside_storey":1})
        self.assertEqual(result["removed_members"],[("Rooms",30,2,"linked-room")])
        self.assertFalse(result["native_reopen_verified"])

    def test_parallel_ports_need_unambiguous_reciprocal_positions(self):
        def ports(peer):
            return [dict(id=i, origin=[0,0,0], domain="hvac", connected_to=[peer], is_connected=True)
                    for i in (0,1)]
        groups={"Ducts":[dict(element_id=1,mep=dict(connectors=ports(2))),
                         dict(element_id=2,mep=dict(connectors=ports(1)))]}
        _, pairs, unresolved=storey_connections.audit(groups,.1)
        self.assertFalse(pairs)
        self.assertEqual({row[2] for row in unresolved},{"ambiguous"})
