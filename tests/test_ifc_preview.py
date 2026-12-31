import subprocess
import sys
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import numpy as np
import ifcopenshell
import ifcopenshell.api as api
from bsa.box_geometry import box_mesh
from bsa.ifc_preview import extract, run
from bsa.ifc_spatial_terminals import verify_preview_geometry
from bsa.engine import ProjectError

ROOT=Path(__file__).resolve().parents[1]


def rotated_body(unit="millimetre"):
    model = ifcopenshell.file(schema="IFC4")
    api.run("root.create_entity", model, ifc_class="IfcProject")
    if unit in ("foot", "inch"):
        length = api.run("unit.add_conversion_based_unit", model, name=unit)
    else:
        prefix = "MILLI" if unit == "millimetre" else None
        length = api.run("unit.add_si_unit", model, unit_type="LENGTHUNIT", prefix=prefix)
    api.run("unit.assign_unit", model, units=[length])
    context = api.run("context.add_context", model, context_type="Model")
    body = api.run("context.add_context", model, context_type="Model", context_identifier="Body",
                   target_view="MODEL_VIEW", parent=context)
    obj = api.run("root.create_entity", model, ifc_class="IfcPipeFitting")
    rep = api.run("geometry.add_wall_representation", model, context=body, length=2, height=1, thickness=.3)
    api.run("geometry.assign_representation", model, product=obj, representation=rep)
    matrix = np.array([[0.,-1,0,10],[1,0,0,20],[0,0,1,30],[0,0,0,1]])
    api.run("geometry.edit_object_placement", model, product=obj, matrix=matrix, is_si=True)
    port = api.run("system.add_port", model, element=obj)
    port.Name = "Independent fixture"
    matrix[:3, 3] = [10, 22, 30.5]
    api.run("geometry.edit_object_placement", model, product=port, matrix=matrix, is_si=True)
    return model, obj, port, body


class IFCPreviewTests(unittest.TestCase):
    def test_adapters_and_workflow_methods_do_not_load_electrical_rules(self):
        probe = """
import sys
sys.path.insert(0, "src")
from bsa import ids_check, ifc_metadata, ifc_query, ifc_property_units, workflow_methods
methods = workflow_methods.bim_method_paths({"kind": "ifc_preview"})
assert {p.name for p in methods} == {"ifc_preview.py", "ifc_port_inventory.py", "box_geometry.py"}
assert {"ifcopenshell", "numpy"}.isdisjoint(sys.modules)
from bsa import box_geometry, ifc_preview, ifc_spatial_terminals
assert {"bsa.engine", "bsa.three_phase"}.isdisjoint(sys.modules)
from bsa import engine, project_inputs
for adapter in (ids_check, ifc_metadata, ifc_query, ifc_property_units, box_geometry, ifc_preview):
    assert adapter.ProjectError is engine.ProjectError is project_inputs.ProjectError
"""
        subprocess.run([sys.executable, "-B", "-c", probe], cwd=ROOT, check=True, timeout=30)

    def test_metre_and_conversion_units_align_saved_ports_and_body(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "runs") as tmp:
            for unit in ("metre", "foot", "inch"):
                with self.subTest(unit=unit):
                    model, obj, _, _ = rotated_body(unit)
                    path = Path(tmp) / (unit + ".ifc")
                    model.write(str(path))
                    vertices, _, ports, _ = extract(path, obj.GlobalId)
                    np.testing.assert_allclose(vertices.min(axis=0), [9.7, 20, 30])
                    np.testing.assert_allclose(vertices.max(axis=0), [10, 22, 31])
                    np.testing.assert_allclose(ports[0]["position_m"], [10, 22, 30.5])

    def test_saved_nested_conversion_cannot_mix_native_and_port_scales(self):
        model, obj, _, _ = rotated_body("inch")
        inch, = model.by_type("IfcProject")[0].UnitsInContext.Units
        foot = api.run("unit.add_conversion_based_unit", model, name="foot")
        inch.ConversionFactor.UnitComponent = foot
        inch.ConversionFactor.ValueComponent.wrappedValue = 1 / 12
        with tempfile.TemporaryDirectory(dir=ROOT / "runs") as tmp:
            path, out = Path(tmp) / "model.ifc", Path(tmp) / "preview"
            model.write(str(path))
            with self.assertRaisesRegex(ProjectError, "native mesh and project length scales differ"):
                run(path, obj.GlobalId, out)
            self.assertFalse(out.exists())

    def test_invalid_saved_units_fail_before_native_meshing(self):
        model, obj, _, _ = rotated_body()
        project, = model.by_type("IfcProject")
        assignment = project.UnitsInContext
        mm, = assignment.Units
        metre = api.run("unit.add_si_unit", model, unit_type="LENGTHUNIT")
        second = api.run("unit.add_si_unit", model, unit_type="TIMEUNIT")
        foot = api.run("unit.add_conversion_based_unit", model, name="foot")
        with tempfile.TemporaryDirectory(dir=ROOT / "runs") as tmp:
            path, out = Path(tmp) / "model.ifc", Path(tmp) / "preview"

            def reject(label, error):
                model.write(str(path))
                with self.subTest(case=label), patch("ifcopenshell.geom.create_shape") as mesher:
                    with self.assertRaisesRegex(ProjectError, error):
                        run(path, obj.GlobalId, out)
                    mesher.assert_not_called()
                    self.assertFalse(out.exists())

            project.UnitsInContext = None
            reject("no assignment", "one explicit length unit")
            project.UnitsInContext = assignment
            for units in ([second], [mm, metre], [metre, mm]):
                assignment.Units = units
                reject(str(units), "one explicit length unit")
            assignment.Units = [foot]
            for factor in (0., -1.):
                foot.ConversionFactor.ValueComponent.wrappedValue = factor
                reject(str(factor), "conversion factor")
            foot.ConversionFactor.ValueComponent.wrappedValue = 1.
            foot.ConversionFactor.UnitComponent = second
            reject("wrong unit", "SI metre")
            foot.ConversionFactor.UnitComponent = foot
            with patch("ifcopenshell.util.unit.calculate_unit_scale", side_effect=AssertionError):
                reject("cycle", "Cyclic")

    def test_mesh_indices_must_describe_real_vertices(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "runs") as tmp:
            model, obj, _, _ = rotated_body()
            path = Path(tmp) / "model.ifc"
            model.write(str(path))
            vertices, faces, _, _ = extract(path, obj.GlobalId)
            for kind in (np.int32, np.int64, np.uint32, np.uint64):
                self.assertAlmostEqual(box_mesh(vertices, faces.astype(kind))[2], .6)
            last = faces == len(vertices) - 1
            for invalid in (np.where(last, -1, faces), np.where(last, len(vertices), faces),
                            faces.astype(float), faces.astype(bool), faces[:, :2], faces.flatten(), faces[:0]):
                with self.subTest(dtype=invalid.dtype, shape=invalid.shape):
                    with self.assertRaisesRegex(ProjectError, "integer vertex indices"):
                        box_mesh(vertices, invalid)
                    with patch("bsa.ifc_preview.shape.get_faces", return_value=invalid):
                        with self.assertRaisesRegex(ProjectError, "integer vertex indices"):
                            extract(path, obj.GlobalId)
            for invalid in (vertices[:, :2], vertices.flatten(), vertices[:0], vertices * np.nan):
                with self.assertRaisesRegex(ProjectError, "finite nonempty 3D"):
                    box_mesh(invalid, faces)

    def test_millimetre_rotated_body_and_port_use_world_metres(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'runs') as tmp:
            f, obj, p, body = rotated_body()
            other=api.run('root.create_entity',f,ifc_class='IfcPump')
            path=Path(tmp)/'model.ifc';f.write(str(path))
            v,faces,ports,omitted=extract(path,obj.GlobalId)
            self.assertTrue(np.allclose(v.min(axis=0),[9.7,20,30]))
            self.assertTrue(np.allclose(v.max(axis=0),[10,22,31]))
            self.assertTrue(np.allclose(ports[0]['position_m'],[10,22,30.5]))
            self.assertEqual(ports[0]['axis'],[0,0,1])
            self.assertEqual(ports[0]['owner_guid'],obj.GlobalId)
            self.assertEqual(omitted,[other.GlobalId])
            self.assertGreater(len(faces),0)
            # Two independently placed bodies must both contribute to world bounds.
            other_rep=api.run('geometry.add_wall_representation',f,context=body,length=1,height=1,thickness=.2)
            api.run('geometry.assign_representation',f,product=other,representation=other_rep)
            other_matrix=np.eye(4);other_matrix[:3,3]=[40,50,60]
            api.run('geometry.edit_object_placement',f,product=other,matrix=other_matrix,is_si=True)
            f.write(str(path))
            with patch.object(ifcopenshell, "open", wraps=ifcopenshell.open) as opened:
                combined=run(path,obj.GlobalId,Path(tmp)/'preview',[other.GlobalId])
                self.assertEqual(opened.call_count, 1)
                verify_preview_geometry(path, [obj.GlobalId, other.GlobalId], [], combined)
                self.assertEqual(opened.call_count, 2)
            self.assertTrue(np.allclose(combined['world_bounds_m'],[[9.7,20,30],[41,50.2,61]]))
            self.assertEqual(combined['omitted_element_guids'],[])
            self.assertEqual(len(combined['ports']),1)
            with self.assertRaisesRegex(ProjectError,'unique'):
                run(path,obj.GlobalId,Path(tmp)/'duplicate',[obj.GlobalId])
            # A failed read must never supply the next preview, even at the same path.
            original_open = ifcopenshell.open
            other_matrix[0, 3] = 44
            api.run('geometry.edit_object_placement',f,product=other,matrix=other_matrix,is_si=True)

            def replace_after_read(filename):
                model = original_open(filename)
                f.write(filename)
                return model

            rejected = Path(tmp) / "replaced"
            with patch.object(ifcopenshell, "open", replace_after_read):
                with self.assertRaisesRegex(ProjectError, "source IFC changed during preview"):
                    run(path, obj.GlobalId, rejected, [other.GlobalId])
            self.assertFalse(rejected.exists())
            with self.assertRaisesRegex(ValueError, "mesh inventory differs"):
                verify_preview_geometry(path, [obj.GlobalId, other.GlobalId], [], combined)
            changed = run(path, other.GlobalId, Path(tmp) / "updated", context_guids=[obj.GlobalId])
            self.assertEqual(changed["world_bounds_m"][1], [45, 50.2, 61])
            self.assertEqual(changed["ports"], [])
            self.assertEqual(changed["context_ports_not_drawn"], combined["ports"])
            verify_preview_geometry(path, [other.GlobalId], [obj.GlobalId], changed)
            other.Representation=None
            p.ObjectPlacement=None;f.write(str(path))
            with self.assertRaisesRegex(ProjectError,'placement missing'):extract(path,obj.GlobalId)
            with self.assertRaisesRegex(ProjectError,'represented'):extract(path,other.GlobalId)
