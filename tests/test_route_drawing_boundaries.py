"""Exercise the public CAD contracts without a native authoring session."""

from pathlib import Path
import subprocess
import sys
import unittest

from bsa import module_source

ROOT = Path(__file__).resolve().parents[1]


class RouteDrawingBoundaries(unittest.TestCase):
    def test_general_drawing_checks_do_not_load_electrical_rules(self):
        probe = """
import sys
sys.path.insert(0, 'src')
from bsa import cad_path_checks, cad_text_layout, cad_intake, cad_sheet, native_cad, route_annotations
from bsa import drawing_document, drawing_layout, drawing_labels, drawing_plot
assert 'bsa.engine' not in sys.modules and 'bsa.cad_overlay' not in sys.modules
assert drawing_document.equivalent is drawing_layout.equivalent is cad_path_checks.equivalent
methods = drawing_document.methods()
assert 'cad_path_checks.py' in methods and 'cad_overlay.py' not in methods
"""
        subprocess.run([sys.executable, "-B", "-c", probe], check=True, cwd=ROOT, timeout=30)

    def test_overlay_snapshot_api_does_not_activate_the_electrical_command(self):
        probe = """
import sys
sys.path.insert(0, 'src')
from bsa import cad_overlay, cad_path_checks
assert cad_overlay.equivalent is cad_path_checks.equivalent
assert cad_overlay.equivalent({'points': [[0.0, 3]]}, {'points': [[1e-8, 3.0]]})
forbidden = {'bsa.engine', 'bsa.native_cad', 'bsa.cad_intake', 'ezdxf', 'numpy'}
assert forbidden.isdisjoint(sys.modules), sorted(forbidden.intersection(sys.modules))
"""
        subprocess.run([sys.executable, "-I", "-S", "-B", "-c", probe], check=True, cwd=ROOT, timeout=30)

    def test_geometry_and_readback_load_without_hosts_or_writers(self):
        # A fresh interpreter keeps prior test imports from concealing eager SDK work.
        probe = """
import sys
sys.path.insert(0, 'src')
from bsa import cad_path_checks
assert 'bsa.route_annotations' not in sys.modules
from bsa import ifc_route_source, route_annotation_audit
forbidden = {
    'ezdxf', 'ifcopenshell', 'numpy', 'bsa.cad_overlay', 'bsa.native_cad', 'bsa.cad_sheet',
    'bsa.ifc_native', 'bsa.route_dxf', 'bsa.ifc_route_drawing', 'bsa.route_drawing_qa',
}
assert forbidden.isdisjoint(sys.modules), sorted(forbidden.intersection(sys.modules))
"""
        subprocess.run([sys.executable, "-I", "-S", "-B", "-c", probe], check=True, cwd=ROOT)

    def test_old_public_names_reuse_the_same_checks(self):
        from bsa import cad_overlay, cad_path_checks, ifc_native, ifc_route_drawing, ifc_route_source
        from bsa import route_annotation_audit, route_coordination_drawing, route_drawing_qa, route_dxf

        for entry in (ifc_route_drawing, route_coordination_drawing):
            self.assertIs(entry.extract, ifc_route_source.extract)
            self.assertIs(entry.draw, route_dxf.draw)
        self.assertIs(route_coordination_drawing.obstacle_rows, ifc_route_source.obstacle_rows)
        self.assertIs(ifc_native.identity, cad_overlay.identity)
        self.assertIs(route_drawing_qa.audit_saved, route_annotation_audit.audit_saved)
        for name in ("precise", "enters", "distance", "raw_space_markers"):
            self.assertIs(getattr(route_drawing_qa, name), getattr(cad_path_checks, name))

    def test_workflow_pins_sources_used_by_saved_route_and_cable_checks(self):
        from bsa import cable_route_audit
        from bsa.workflow import validate_plan

        _, paths = validate_plan(ROOT / "examples/circular-elbow/delivery-plan.json")
        shared = {module_source("cad_path_checks.py"), module_source("cad_overlay.py")}
        route = {"ifc_route_source.py", "route_dxf.py", "route_annotation_audit.py", "route_annotations.py"}
        self.assertTrue(shared | {module_source(name) for name in route} <= paths)
        self.assertTrue(shared | {module_source("cad_text_layout.py")} <= cable_route_audit.inputs())
