"""Exercise IFC fingerprints and CAD method boundaries with native SDK objects."""
from pathlib import Path
import subprocess
import sys
import unittest

import ifcopenshell
import ifcopenshell.api as api
from ifcopenshell.util.element import get_psets

from bsa import module_source
from bsa.shape_evidence import ProductEvidence


class ShapeEvidenceTests(unittest.TestCase):
    def test_native_type_and_step_ids_are_local_to_each_model(self):
        evidence = ProductEvidence(ifcopenshell.entity_instance, get_psets)
        first, second = ifcopenshell.file(schema='IFC4'), ifcopenshell.file(schema='IFC4')
        a = first.create_entity('IfcCartesianPoint', (0., 1., 2.))
        b = second.create_entity('IfcCartesianPoint', (0., 1., 3.))
        self.assertEqual(a.id(), b.id())
        self.assertEqual(evidence.value([a, b]), [evidence.value(a), evidence.value(b)])
        self.assertNotEqual(evidence.value(a), evidence.value(b))

        class Lookalike:
            def is_a(self):
                return 'IfcCartesianPoint'

            def id(self):
                raise AssertionError('A foreign object entered native traversal')

        lookalike = Lookalike()
        self.assertIs(evidence.value(lookalike), lookalike)

    def test_context_properties_and_shape_are_distinct_evidence(self):
        from bsa import duct_fitting_chain as chain, duct_fitting_data, route_join

        model = ifcopenshell.file(schema='IFC4')
        point = model.create_entity('IfcCartesianPoint', (0., 1., 2.))
        context = model.create_entity(
            'IfcGeometricRepresentationContext', ContextIdentifier='Test', CoordinateSpaceDimension=3,
            WorldCoordinateSystem=model.create_entity('IfcAxis2Placement3D', point),
        )
        body = model.create_entity(
            'IfcShapeRepresentation', ContextOfItems=context,
            RepresentationIdentifier='Body', RepresentationType='Point', Items=[point],
        )
        shape = model.create_entity('IfcProductDefinitionShape', Representations=[body])
        product = model.create_entity('IfcDuctFitting', GlobalId=ifcopenshell.guid.new(), Representation=shape)
        pset = api.run('pset.add_pset', model, product=product, name='Evidence')
        api.run('pset.edit_pset', model, pset=pset, properties={'Class': 'test'})
        expected = '1f1c76ce0d095a1a6b22586117237b45e98f73ae50389ab957f27307a91a69af'
        before = chain.value(context)
        context.ContextIdentifier = 'Updated'
        self.assertNotEqual(chain.value(context), before)
        self.assertIn('id', get_psets(product)['Evidence'])
        self.assertEqual(chain.properties(product), {'Evidence': {'Class': 'test'}})
        for reader in (chain, duct_fitting_data, route_join):
            self.assertEqual(reader.shape_hash(product), expected)
        point.Coordinates = (0., 1., 2.001)
        self.assertNotEqual(chain.shape_hash(product), expected)

    def test_section_import_does_not_load_network_analysis_or_fitting_authoring(self):
        probe = """
import sys
sys.path.insert(0, 'src')
from bsa import drawing_ifc_sections
forbidden = {
    'bsa.duct_fitting_chain', 'bsa.source_network_drawing', 'bsa.source_network_analysis',
    'ifcopenshell', 'manifold3d', 'shapely',
}
assert forbidden.isdisjoint(sys.modules), sorted(forbidden.intersection(sys.modules))
"""
        root = Path(__file__).resolve().parents[1]
        subprocess.run([sys.executable, '-I', '-B', '-c', probe], cwd=root, check=True)

    def test_method_records_follow_the_implementations(self):
        from bsa import duct_fitting_chain, mesh_projection, source_fitting_data
        from bsa import source_cross_network, source_compound_network, source_tee_network
        from bsa import source_network_drawing, source_network_delivery

        for module in (duct_fitting_chain, source_tee_network, source_cross_network,
                       source_compound_network, source_fitting_data):
            with self.subTest(module=module.__name__):
                self.assertIn(module_source('shape_evidence.py'), module.methods())
        self.assertIs(source_network_drawing.project, mesh_projection.project)
        for module in (source_network_drawing, source_network_delivery):
            self.assertIn(module_source('mesh_projection.py'), module.methods())
