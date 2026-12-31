"""Regression controls for numerical holes in saved IFC silhouettes."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import ezdxf
import ifcopenshell
import ifcopenshell.api as api
import numpy as np
from shapely import MultiPolygon, Polygon, box, polygons, union_all

from bsa import mesh_projection as projection
from bsa import source_network_delivery as delivery
from bsa import source_network_drawing as drawing
from bsa.source_refs import file_hash

ROOT = Path(__file__).resolve().parents[1]

# Eight overlapping projected triangles from the circular-elbow fixture.
# XY translated by (-0.236, -0.103) m and rounded to 0.1 nm for this reproducer.
XY = np.array([
    [8497330, 79291348], [9285768, 79660615], [10545227, 80250485], [15125987, 82395895],
    [24981068, 43392846], [25774993, 43750163], [27043218, 44320944], [31655858, 46396925],
    [40920743, 7249481], [41719974, 7594766], [42996674, 8146329], [47640142, 10152407],
]) / 1e10
VERTICES = np.column_stack([XY, np.zeros(len(XY))])
FACES = np.array([[6, 10, 4], [9, 5, 7], [11, 7, 5], [4, 8, 6],
                  [4, 0, 6], [1, 5, 7], [6, 2, 4], [3, 7, 5]])


class ProjectionSeamTests(unittest.TestCase):
    def test_overlap_creates_a_grid_hole_entirely_covered_by_original_triangles(self):
        triangles = polygons(XY[FACES])
        raw = union_all(triangles)
        grid = union_all(triangles, grid_size=projection.GRID_M)
        hole, = grid.interiors
        self.assertTrue(raw.covers(Polygon(hole)))
        self.assertFalse(any(t.covers(Polygon(hole)) for t in triangles))
        for allow_raw in (True, False):
            review = []
            result, = projection.project(
                VERTICES, FACES, retain_raw_on_cleanup_failure=allow_raw, review=review,
            )
            self.assertFalse(result.interiors)
            self.assertEqual(list(result.exterior.coords), list(grid.exterior.coords))
            self.assertTrue(raw.covers(result.difference(grid)))
            item, = review
            self.assertEqual(item['kind'], 'covered_seams_removed')
            self.assertEqual(item['covered_rings'], [dict(part=0, ring=0, area_m2=Polygon(hole).area)])
            self.assertEqual(item['grid_area_error_m2'], abs(grid.area - raw.area))
            self.assertEqual(item['candidate_area_error_m2'], abs(result.area - raw.area))
            self.assertLessEqual(item['candidate_area_error_m2'], item['area_bound_m2'])

    def test_keep_real_holes_slots_and_islands_even_when_ring_edges_are_covered(self):
        sheet = box(0, 0, 4, 4).difference(box(3, 2, 3.0000001, 5))
        opening = box(1, 1, 2, 2)
        island = box(1.25, 1.25, 1.75, 1.75)
        other = box(6, 0, 7, 1)
        raw = MultiPolygon([sheet.difference(opening), island, other])
        self.assertTrue(raw.covers(opening.exterior))
        self.assertFalse(raw.covers(opening))
        gap = box(6.4, .4, 6.40000001, .5)
        grid = MultiPolygon([raw.geoms[0], island, other.difference(gap)])
        review = []
        result = projection._remove_grid_seams(raw, grid, review)
        self.assertTrue(result.equals(raw))
        self.assertEqual([len(p.interiors) for p in result.geoms], [1, 0, 0])
        self.assertTrue(result.geoms[0].equals_exact(grid.geoms[0], 0))
        self.assertEqual(review[0]['covered_rings'][0]['part'], 2)

    def test_never_fill_a_partly_covered_hole_or_merge_components(self):
        outside = box(0, 0, 1, 1)
        missing = box(.5, .5, .50000001, .51)
        grid = outside.difference(missing)
        raw = outside.difference(box(.5, .5, .500000001, .501))
        self.assertIs(projection._remove_grid_seams(raw, grid, []), grid)
        island = box(.500000002, .502, .500000003, .503)
        nested = MultiPolygon([grid, island])
        review = []
        self.assertIs(projection._remove_grid_seams(outside, nested, review), nested)
        self.assertEqual(review[0]['kind'], 'covered_seams_retained')

    def test_covered_hole_is_retained_if_filling_would_exceed_the_area_bound(self):
        raw = box(0, 0, .01, .01)
        g = projection.GRID_M
        lo, hi = .005 - 1.5*g, .005 + 1.5*g
        grid = raw.buffer(2*g).difference(box(lo, lo, hi, hi))
        self.assertTrue(projection._within_bounds(raw, grid))
        review = []
        self.assertIs(projection._remove_grid_seams(raw, grid, review), grid)
        item, = review
        self.assertEqual(item['kind'], 'covered_seams_retained')
        self.assertGreater(item['candidate_area_error_m2'], item['area_bound_m2'])

    def test_invalid_unsnapped_union_is_never_proof(self):
        invalid = Polygon([(0, 0), (1, 1), (1, 0), (0, 1)])
        for raw in (invalid, Polygon()):
            with patch('shapely.union_all', side_effect=[raw, box(0, 0, 1, 1)]):
                with self.assertRaisesRegex(ValueError, 'Valid raw'):
                    projection.project(VERTICES, FACES, retain_raw_on_cleanup_failure=True, review=[])


def write_mesh(source):
    """Open surface test excerpt, used only for IFC projection and DXF replay."""
    model = ifcopenshell.file(schema='IFC4')
    api.run('root.create_entity', model, ifc_class='IfcProject')
    length = api.run('unit.add_si_unit', model, unit_type='LENGTHUNIT')
    api.run('unit.assign_unit', model, units=[length])
    context = api.run('context.add_context', model, context_type='Model')
    body = api.run('context.add_context', model, context_type='Model', context_identifier='Body',
                   target_view='MODEL_VIEW', parent=context)
    obj = api.run('root.create_entity', model, ifc_class='IfcPipeFitting', name='Synthetic mesh excerpt')
    tess = model.createIfcTriangulatedFaceSet(
        Coordinates=model.createIfcCartesianPointList3D(VERTICES.tolist()),
        Closed=False, CoordIndex=(FACES + 1).tolist(),
    )
    obj.Representation = model.createIfcProductDefinitionShape(
        Representations=[model.createIfcShapeRepresentation(body, 'Body', 'Tessellation', [tess])],
    )
    api.run('geometry.edit_object_placement', model, product=obj, matrix=np.eye(4), is_si=True)
    model.write(str(source / 'Supply Network.ifc'))
    record = dict(source=str(source), products=[{'guid': obj.GlobalId}], original_requirement_ids=['synthetic'])
    (source / 'analysis.json').write_text(json.dumps(record))
    return obj.GlobalId


class ProjectionReplayTests(unittest.TestCase):
    def test_reinserted_grid_hole_fails_after_rehash_even_inside_existing_area_and_distance_limits(self):
        with TemporaryDirectory(dir=ROOT / 'runs') as folder:
            source, out = Path(folder) / 'source', Path(folder) / 'drawing'
            source.mkdir()
            guid = write_mesh(source)
            # Only the upstream analysis is synthetic. Use the actual saved IFC and DXF.
            with patch.object(drawing.analysis, 'verify'):
                record = drawing.run(source, out)
            delivery.audit_projection(out, source)
            path = out / 'drawing.json'
            review, = record['projection_review_records']
            self.assertEqual(review['guid'], guid)
            path.write_text(json.dumps(dict(record, projection_review_records=[])))
            with self.assertRaisesRegex(ValueError, 'Projection review'):
                delivery.audit_projection(out, source)

            grid = union_all(polygons(XY[FACES]), grid_size=projection.GRID_M)
            self.assertTrue(projection._within_bounds(Polygon(grid.exterior), grid))
            dxf = out / 'Supply Network Plan.dxf'
            doc = ezdxf.readfile(dxf)
            extra = doc.modelspace().add_lwpolyline(
                list(grid.interiors[0].coords)[:-1], close=True, dxfattribs={'layer': 'BSA_NETWORK_OUTLINE'},
            )
            extra.set_xdata('BSA_IFC', [(1000, guid)])
            doc.saveas(dxf)
            record['products'][0]['handles'].append(extra.dxf.handle)
            record['artifacts'][dxf.name] = file_hash(dxf)
            path.write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError, 'ring count'):
                delivery.audit_projection(out, source)

    def test_moving_a_hole_between_parts_preserves_total_count_but_fails_replay(self):
        hole = box(.4, .4, .40000001, .5)
        a, b = box(0, 0, 1, 1), box(2, 0, 3, 1)
        expected = [a.difference(hole), b]
        saved = {'one': a, 'void': hole, 'two': b}
        delivery._check_rings(expected, list(saved), saved)
        saved['void'] = box(2.4, .4, 2.40000001, .5)
        with self.assertRaisesRegex(ValueError, 'ring geometry'):
            delivery._check_rings(expected, list(saved), saved)
