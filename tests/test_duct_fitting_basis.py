"""Duct fitting source evidence must be checkable without native engines."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from bsa import duct_fitting_basis as basis, source_refs, workspace

ROOT = Path(__file__).resolve().parents[1]


class DuctFittingBasisTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT / 'runs')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.original = self.root / 'source.txt'
        self.original.write_bytes(b'Synthetic source')
        self.path = self.root / 'basis.json'
        self.data = dict(
            sources=dict(test=dict(document=self.original.name, sha256=source_refs.file_hash(self.original),
                                   citation='Synthetic', edition='test')),
            tables=[dict(
                source_id='test', citation_location='fixture', classification='synthetic',
                applicability_note='Control only', friction_scope='local_dynamic_only',
                product_guid='body', geometry_sha256='0' * 64, inlet_port_guid='a',
                outlet_port_guid='b', reference_port_guid='a', transition_family='centred_one_plane',
                axes=[dict(quantity='bend_angle_deg', values=[0, 90])],
                conditions=[dict(quantity='major_taper_angle_deg', minimum=0, maximum=180)],
                coefficients=[-1, None],
            )],
        )
        self.path.write_bytes(json.dumps(self.data).encode('utf-8-sig'))

    def test_original_bytes_and_document_only(self):
        data, pins = basis.prepare(self.path)
        self.assertEqual(data, self.data)
        self.assertEqual(pins, {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
                                for p in (self.path, self.original)})

    def test_replaced_table_is_not_pinned_to_the_new_bytes(self):
        read = Path.read_bytes

        def replace_after_read(path):
            raw = read(path)
            if path == self.path:
                self.data['tables'][0]['coefficients'] = [0, 1]
                path.write_bytes(json.dumps(self.data).encode())
            return raw

        with patch.object(Path, 'read_bytes', replace_after_read), self.assertRaisesRegex(ValueError, 'changed'):
            basis.prepare(self.path)

    def test_replaced_document_is_rejected_before_return(self):
        digest = source_refs.file_hash

        def replace_after_hash(path):
            sha = digest(path)
            if Path(path) == self.original:
                self.original.write_bytes(b'Replacement')
            return sha

        with patch.object(source_refs, 'file_hash', replace_after_hash), self.assertRaisesRegex(ValueError, 'changed'):
            basis.prepare(self.path)

    def test_changing_projects_cannot_combine_a_table_and_an_out_of_scope_document(self):
        first, second = self.root / 'a', self.root / 'b'
        first.mkdir()
        second.mkdir()
        document = second / 'source.txt'
        document.write_bytes(self.original.read_bytes())
        self.data['sources']['test']['document'] = str(document)
        table = first / 'basis.json'
        table.write_text(json.dumps(self.data))
        read = Path.read_bytes

        def change_project(path):
            raw = read(path)
            if path == table:
                os.environ['BSA_PROJECT_ROOT'] = str(second)
            return raw

        with (patch.object(workspace, 'ROOT', self.root / 'tool'),
              patch.dict(os.environ, {'BSA_PROJECT_ROOT': str(first)}),
              patch.object(Path, 'read_bytes', change_project),
              patch.object(source_refs, 'file_hash', wraps=source_refs.file_hash) as digest):
            with self.assertRaisesRegex(ValueError, 'repository location'):
                basis.prepare(table)
            digest.assert_not_called()

    def test_host_change_after_an_allowed_read_blocks_release(self):
        digest = source_refs.file_hash

        def change_project(path):
            sha = digest(path)
            os.environ['BSA_PROJECT_ROOT'] = str(self.root)
            return sha

        with (patch.dict(os.environ, {'BSA_PROJECT_ROOT': ''}),
              patch.object(source_refs, 'file_hash', change_project),
              self.assertRaisesRegex(ValueError, 'Host workspace changed')):
            basis.prepare(self.path)

    def test_table_validation_without_sdk_or_engine(self):
        probe = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from bsa import duct_fitting_basis
assert 'bsa.engine' not in sys.modules
from bsa.workflow_validation.context import ValidationContext
from bsa.workflow_validation.fittings import check_duct_fitting_data
root = Path(sys.argv[2])
from bsa.workflow_checks import verify
context = ValidationContext(root, {}, set(), {'chain': {'kind': 'duct_fitting_chain'}}, verify_workflow=verify)
check_duct_fitting_data(dict(id='data', kind='duct_fitting_data', depends_on='chain', basis='basis.json'), context)
assert context.inputs == {root / 'basis.json', root / 'source.txt', *duct_fitting_basis.methods()}
for name in ('ifcopenshell', 'numpy', 'scipy', 'manifold3d', 'bsa.duct_fitting_data', 'bsa.duct_chain_analysis',
             'bsa.duct_fitting_chain', 'bsa.duct_elbow_quantities', 'bsa.duct_transition_quantities'):
    assert name not in sys.modules, name
"""
        subprocess.run([sys.executable, '-I', '-S', '-B', '-c', probe, str(ROOT / 'src'), str(self.root)], check=True)

    def test_legacy_owners_and_native_method_lists(self):
        from bsa import duct_elbow_quantities, duct_fitting_data, duct_loss_tables, duct_transition_quantities, source_fitting_data

        for name in ('prepare', 'number', 'QUANTITIES', 'ANGLES', 'ANGLE_QUANTITIES',
                     'TRANSITION_QUANTITIES', 'ELBOW_QUANTITIES'):
            self.assertIs(getattr(duct_fitting_data, name), getattr(basis, name))
        self.assertIs(duct_transition_quantities.QUANTITIES, basis.TRANSITION_QUANTITIES)
        self.assertIs(duct_transition_quantities.ANGLE_QUANTITIES, basis.ANGLE_QUANTITIES)
        self.assertIs(duct_transition_quantities.FAMILIES, basis.FAMILIES)
        self.assertIs(duct_elbow_quantities.QUANTITIES, basis.ELBOW_QUANTITIES)
        native = set(duct_fitting_data.methods())
        self.assertTrue(native.issuperset(basis.methods()))
        self.assertIn(Path(duct_transition_quantities.__file__), native)
        self.assertIn('_rgi.py', {p.name for p in native})
        network = set(source_fitting_data.methods())
        shared = set(duct_loss_tables.methods())
        self.assertIn(Path(duct_loss_tables.__file__), shared)
        self.assertEqual(native, shared | {Path(duct_fitting_data.__file__)})
        self.assertTrue(network.issuperset(shared | {Path(duct_elbow_quantities.__file__)}))
        self.assertNotIn(Path(duct_fitting_data.__file__), network)
        self.assertIn('circular_elbow.py', {p.name for p in network})
        with patch('bsa.duct_loss_tables.importlib.metadata.version', return_value='0.0.0'):
            for provider in (duct_fitting_data, source_fitting_data):
                with self.subTest(provider=provider.__name__), self.assertRaisesRegex(ValueError, 'Pinned SciPy'):
                    provider.methods()
