import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from bsa.workflow import execute,verify
from bsa.workflow_status import diagnose
from bsa.cli import digest

ROOT=Path(__file__).resolve().parents[1]


class ModularDrawingTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=ROOT/'runs');self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        for name in ('modular-drawing-plan.json','modular/drawing-authoring.json','modular/drawing-brief.md','water-loop-ifc/model.json','water-loop-ifc/views-settings.json'):
            dest=self.root/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes((ROOT/'examples'/name).read_bytes())
        self.plan=self.root/'modular-drawing-plan.json'

    def test_verified_model_artifact_feeds_complete_views_without_native_runtime(self):
        from bsa import module_source, workflow_artifacts, workflow_modules

        out=self.root/'run';result=execute(self.plan,out)
        self.assertEqual([r['status'] for r in result['tasks'].values()],['pass','pass','pending','pending'])
        self.assertTrue(verify(out)['integrity_pass']);self.assertTrue(diagnose(self.plan,out)['integrity_pass'])
        self.assertIs(workflow_modules.authored_model, workflow_artifacts.authored_model)
        receipt = json.loads((out / 'model/result.json').read_bytes())
        for name in ('ifc_model_evidence.py', 'providers/ifc_authoring.py', 'bim.py', 'box_geometry.py'):
            path = module_source(name)
            for pins in (result['inputs'], result['runtime_inputs'], receipt['inputs']):
                self.assertEqual(pins[str(path)], digest(path))
        views=json.loads((out/'views/views.json').read_text())
        self.assertEqual(views['inputs'][str(out/'model/native/model.ifc')],digest(out/'model/native/model.ifc'))
        self.assertEqual(len(views['axis_coverage']),6);self.assertEqual(len(views['views']),3)
        self.assertFalse((out/'native').exists())
        original = Path(receipt['request']['path'])
        alias = original.with_name('other-request.json')
        alias.write_bytes(original.read_bytes())
        receipt['request']['path'] = str(alias)
        receipt['inputs'][str(alias)] = receipt['inputs'].pop(str(original))
        saved = out / 'model/result.json'
        saved.write_text(json.dumps(receipt))
        result['artifact_hashes']['model/result.json'] = digest(saved)
        (out / 'workflow.json').write_text(json.dumps(result))
        model, _ = workflow_artifacts.authored_model(out, dict(id='model'))
        self.assertEqual(model, out / 'model/native/model.ifc')
        self.assertIn('Producer request differs from the declared source task', str(verify(out)['issues']))

    def test_owned_properties_and_connection_sources_survive_native_roundtrip(self):
        import ifcopenshell
        from bsa import bim

        source = self.root / 'electrical.json'
        data = json.loads((ROOT / 'examples/mep-ifc/project.json').read_bytes())
        data['systems'][0]['properties'] = {'Measured': False}
        source.write_text(json.dumps(data))
        folder = self.root / 'electrical'
        original = bim.run(source, folder)
        model = folder / 'model.ifc'
        self.assertEqual(bim.inspect_saved(source, model), (original, []))
        native = ifcopenshell.open(str(model))
        native.by_type('IfcRelConnectsPorts')[0].Description = 'Undeclared source'
        changed = self.root / 'changed.ifc'
        native.write(str(changed))
        replay, _ = bim.inspect_saved(source, changed)
        self.assertFalse(replay['checks']['connection_endpoints_match'])
        self.assertFalse(replay['model_checks_pass'])
        native = ifcopenshell.open(str(model))
        prop = next(p for p in native.by_type('IfcPropertySingleValue') if p.Name == 'Measured')
        prop.NominalValue = native.createIfcInteger(0)
        native.write(str(changed))
        with self.assertRaisesRegex(ValueError, 'Measured'):
            bim.inspect_saved(source, changed)

    def test_authoring_evidence_imports_without_registry_or_ifc_engine(self):
        script = """
import sys
sys.path.insert(0, sys.argv[1])
from bsa import ifc_model_evidence
from bsa.workflow_artifacts import authored_model
for module in ('bsa.modules', 'bsa.providers', 'bsa.workflow_modules', 'ifcopenshell', 'numpy'):
    assert module not in sys.modules, module
"""
        subprocess.run([sys.executable, '-I', '-S', '-B', '-c', script, str(ROOT / 'src')], check=True)

    def test_authoring_reopens_the_actual_ifc_and_checks_rehashed_evidence(self):
        import ifcopenshell
        from bsa import bim, module_source
        from bsa.modules import run, verify_result
        from bsa.workflow_artifacts import authored_model

        folder = self.root / 'model'
        request = ROOT / 'examples/modular/bound-air-authoring.json'
        result = run(request, 'ifcopenshell.bim-authoring', folder)
        self.assertEqual(result['execution']['status'], 'completed')
        producer = dict(id='model', kind='module_authoring')
        receipt = folder / 'result.json'
        model = folder / 'native/model.ifc'
        report = model.with_name('bim-verification.json')
        schema = model.with_name('schema-validation.json')
        saved = {p: p.read_bytes() for p in folder.rglob('*') if p.is_file()}
        with patch.object(bim, 'run', side_effect=AssertionError('Replay must not author a new model')):
            self.assertEqual(authored_model(self.root, producer)[0], model)
        self.assertEqual(saved, {p: p.read_bytes() for p in folder.rglob('*') if p.is_file()})

        def change_native(key):
            native = ifcopenshell.open(str(model))
            duct = native.by_type('IfcDuctSegment')[0]
            if key == 'profile':
                body = next(r for r in duct.Representation.Representations if r.RepresentationIdentifier == 'Body')
                body.Items[0].SweptArea.XDim *= .8
            elif key == 'project':
                native.by_type('IfcProject')[0].Name = 'Another building'
            elif key == 'identity':
                native.by_type('IfcProject')[0].GlobalId = ifcopenshell.guid.new()
            elif key == 'system':
                native.by_type('IfcDistributionSystem')[0].PredefinedType = 'ELECTRICAL'
            elif key == 'tag':
                duct.Tag = 'Another duct'
            elif key == 'space':
                space = native.by_type('IfcSpace')[0]
                mesh = space.Representation.Representations[0].Items[0]
                mesh.Coordinates.CoordList = [(x, y, 2 * z) for x, y, z in mesh.Coordinates.CoordList]
            elif key == 'port':
                port = native.by_type('IfcDistributionPort')[0]
                props = port.IsDefinedBy[0].RelatingPropertyDefinition
                props.HasProperties[0].NominalValue = native.createIfcLabel('Changed')
            native.write(str(model))

        for key in ('devices', 'approval', 'checks', 'schema', 'process', 'method', 'profile',
                    'project', 'identity', 'system', 'tag', 'space', 'port'):
            with self.subTest(key=key):
                data = json.loads(saved[receipt])
                native_report = json.loads(saved[report])
                if key == 'devices':
                    native_report['devices'] = []
                elif key == 'approval':
                    native_report['design_accepted'] = 0
                elif key == 'checks':
                    native_report['checks'] = data['payload']['checks'] = {'irrelevant': True}
                elif key == 'schema':
                    schema.write_text('[{"message":"undeclared error"}]')
                elif key == 'process':
                    (folder / 'process.json').write_text('{"returncode":false}')
                elif key == 'method':
                    data['inputs'].pop(str(module_source('ifc_model_evidence.py')))
                else:
                    change_native(key)
                native_report['ifc_sha256'] = data['payload']['model']['sha256'] = digest(model)
                report.write_text(json.dumps(native_report))
                data['payload']['verification']['sha256'] = digest(report)
                data['artifacts'] = {name: digest(folder / name) for name in data['artifacts']}
                receipt.write_text(json.dumps(data))
                try:
                    with self.assertRaises(ValueError):
                        authored_model(self.root, producer)
                finally:
                    for path, content in saved.items():
                        path.write_bytes(content)
        self.assertEqual(verify_result(receipt), result)

    def test_disabled_authoring_blocks_views_and_native_worker(self):
        runtime=self.root/'runtime.exe';runtime.write_text('Mock host runtime identity;never execute')
        with patch('bsa.ifc_views.run_native') as native:
            result=execute(self.plan,self.root/'disabled',autocad=runtime,disabled_module_providers=['ifcopenshell.bim-authoring'])
        native.assert_not_called();self.assertTrue(all(r['status']=='pending' for r in result['tasks'].values()))
        self.assertFalse((self.root/'disabled/views').exists())

    def test_missing_source_segment_label_blocks_native_generation(self):
        settings=self.root/'water-loop-ifc/views-settings.json';data=json.loads(settings.read_text())
        # Keep all references valid while omitting one other segment.
        refs={v['sheet']['reference_ifc_guid'] for v in data['views']}
        omitted=next(g for g in data['labels'] if g not in refs);data['labels'].pop(omitted);settings.write_text(json.dumps(data))
        runtime=self.root/'runtime.exe';runtime.write_text('Mock host runtime identity;never execute')
        with patch('bsa.ifc_views.run_native') as native:result=execute(self.plan,self.root/'incomplete',autocad=runtime)
        native.assert_not_called();self.assertEqual([r['status'] for r in result['tasks'].values()],['pass','fail','pending','pending'])
        self.assertFalse((self.root/'incomplete/native').exists())
