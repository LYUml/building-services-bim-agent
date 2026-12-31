"""The spatial reader and full provider API must verify the same retained evidence."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from bsa import module_contract, module_runtime, modules, project_inputs, spatial_results
from bsa.providers import get_provider
from bsa.source_refs import file_hash
from bsa.workspace import ROOT


class SpatialResultsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT / 'runs')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def disabled(self, name, provider_id, roles):
        provider = get_provider(provider_id)
        sources = {}
        for role in roles:
            source = self.root / (name + '-' + role)
            source.write_bytes(b'Dispatch control only')
            sources[role] = dict(path=source.name, sha256=file_hash(source))
        request = dict(
            schema='bsa.module-request/1', project_id='control', scenario_id='control',
            capability=provider.CAPABILITY, sources=sources,
            coordinate_frame=dict(id='control', kind='source-world-si', length_unit='m', georeferenced=False),
        )
        path = self.root / (name + '.json')
        path.write_text(json.dumps(request))
        result = modules.run(path, provider_id, self.root / name, disabled=True)
        return self.root / name / 'result.json', result

    def test_spatial_evidence_does_not_import_execution_registry_or_optional_engines(self):
        probe = """
import sys
sys.path.insert(0, sys.argv[1])
from bsa import spatial_results
assert len(spatial_results.CONTRACTS) == 5
for module in ('bsa.modules', 'bsa.providers', 'bsa.workflow_validation', 'bsa.workflow_verification',
               'bsa.spatial_terminal_ifc', 'ifcopenshell', 'shapely', 'scipy', 'numpy'):
    assert module not in sys.modules, module
"""
        subprocess.run([sys.executable, '-I', '-S', '-B', '-c', probe, str(ROOT / 'src')], check=True)

    def test_terminal_readers_do_not_import_the_provider_registry_or_workflow_dispatch(self):
        probe = """
import sys
sys.path.insert(0, sys.argv[1])
from bsa import spatial_terminal_ifc, spatial_terminal_search, spatial_stub_friction, spatial_terminal_drawing
for module in ('bsa.providers', 'bsa.modules', 'bsa.workflow_modules', 'bsa.workflow',
               'bsa.workflow_validation', 'bsa.workflow_verification', 'ifcopenshell'):
    assert module not in sys.modules, module
"""
        subprocess.run([sys.executable, '-I', '-B', '-c', probe, str(ROOT / 'src')], check=True)

    def test_all_five_spatial_providers_share_identity_replay_and_method_owners(self):
        roles = {
            'ifcopenshell.box-spaces': ('ifc', 'binding'),
            'moosas.box-space-exchange': ('ifc', 'binding'),
            'ifcopenshell.polygon-spaces': ('ifc', 'settings'),
            'moosas.ifc-room-recognition': ('ifc', 'settings'),
            'moosas.surface-room-recognition': ('geometry', 'expectations'),
        }
        self.assertEqual(set(spatial_results.CONTRACTS), set(roles))
        probe = """
import sys
sys.path.insert(0, sys.argv[1])
from bsa.providers import get_provider
provider = get_provider(sys.argv[2])
assert provider.DESCRIPTION['id'] == sys.argv[2]
assert {name for name in sys.modules if name.startswith('bsa.providers.')} == {provider.__name__}
"""
        for index, (key, fields) in enumerate(roles.items()):
            with self.subTest(key=key):
                subprocess.run([sys.executable, '-I', '-S', '-B', '-c', probe, str(ROOT / 'src'), key], check=True)
                contract = spatial_results.CONTRACTS[key]
                provider = get_provider(key)
                self.assertIs(provider.EVIDENCE, contract)
                for attr in ('DESCRIPTION', 'validate_request', 'verify_evidence'):
                    self.assertIs(getattr(provider, attr), getattr(contract, attr))
                self.assertFalse(hasattr(contract, 'execute'))
                owners = {Path(m.__file__).resolve() for m in (
                    module_runtime, modules, module_contract, project_inputs, spatial_results, provider, contract,
                )}
                self.assertEqual(modules.method_paths(provider), modules.method_paths(contract))
                self.assertTrue(owners <= set(modules.method_paths(provider)))
                path, result = self.disabled(str(index), key, fields)
                self.assertEqual(spatial_results.verify_result(path), result)
                self.assertEqual(modules.verify_result(path), result)
                for owner in (provider, contract, spatial_results):
                    changed = copy.deepcopy(result)
                    changed['inputs'].pop(str(Path(owner.__file__).resolve()))
                    path.write_text(json.dumps(changed))
                    for verify in (spatial_results.verify_result, modules.verify_result):
                        with self.assertRaisesRegex(ValueError, 'omitted current method'):
                            verify(path)

    def test_nonspatial_result_and_sibling_provider_substitution_are_rejected(self):
        path, result = self.disabled('requirements', 'bsa.source-requirements', ('plan',))
        self.assertEqual(modules.verify_result(path), result)
        with self.assertRaisesRegex(ValueError, 'spatial provider'):
            spatial_results.verify_result(path)
        path, result = self.disabled('box', 'ifcopenshell.box-spaces', ('ifc', 'binding'))
        result['provider'] = get_provider('moosas.box-space-exchange').DESCRIPTION
        path.write_text(json.dumps(result))
        for verify in (spatial_results.verify_result, modules.verify_result):
            with self.assertRaisesRegex(ValueError, 'omitted current method'):
                verify(path)
