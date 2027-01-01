import copy
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from bsa.cli import digest
from bsa.modules import run, verify_result
from bsa.module_contract import validate

ROOT=Path(__file__).resolve().parents[1]


class AirAllocationProviderTests(unittest.TestCase):
    def test_typed_air_workflows_import_without_registry_or_engines(self):
        script = """
import sys
sys.path.insert(0, sys.argv[1])
from bsa import module_air_allocation, module_fan
for module in ('bsa.providers', 'bsa.modules', 'bsa.workflow', 'bsa.workflow_modules',
               'ifcopenshell', 'fluids', 'shapely', 'numpy'):
    assert module not in sys.modules, module
"""
        subprocess.run([sys.executable, '-I', '-S', '-B', '-c', script, str(ROOT / 'src')], check=True)

    def test_explicit_partition_executes_and_replays_through_provider(self):
        from shapely.geometry import box, mapping
        project = json.loads(self.project.read_text())
        project.update(service_basis='Synthetic unequal row/column service cells', service_cells={
            'T1': mapping(box(-8, -3, -3, 0)), 'T2': mapping(box(-3, -3, 0, 0)),
            'T3': mapping(box(-8, 0, -3, 3)), 'T4': mapping(box(-3, 0, 0, 3))})
        self.project.write_text(json.dumps(project))
        request = json.loads(self.request.read_text())
        request['sources']['project']['sha256'] = digest(self.project)
        self.request.write_text(json.dumps(request))
        result = run(self.request, 'bsa.classified-air-allocation', self.root/'explicit')
        self.assertEqual(result['execution']['status'], 'completed')
        report = json.loads((self.root/'explicit/analysis/allocation.json').read_text())
        self.assertEqual([t['allocated_load_area_m2'] for t in report['terminals']], [15, 9, 15, 9])
        self.assertEqual(verify_result(self.root/'explicit/result.json')['execution']['status'], 'completed')

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=ROOT/'runs');self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        plan=runpy.run_path(str(ROOT/'examples/hvac-package/build_inputs.py'))['build'](self.root/'inputs')
        self.plan=plan
        data=json.loads(plan.read_text())
        task=next(t for t in data['tasks'] if t['kind']=='air_allocation')
        self.project=(plan.parent/task['project']).resolve()
        self.request=self.root/'request.json'
        self.request.write_text(json.dumps(dict(schema='bsa.module-request/1',project_id='public-control',scenario_id='allocation',capability='analysis.air.classified-allocation',coordinate_frame=dict(id='planar-metres',kind='source-world-si',length_unit='m',georeferenced=False),sources=dict(project=dict(path=os.path.relpath(self.project,self.root),sha256=digest(self.project))))))

    def test_actual_provider_replays_source_and_preserves_pending_acceptance(self):
        result=run(self.request,'bsa.classified-air-allocation',self.root/'output')
        self.assertEqual(result['execution']['status'],'completed')
        verify_result(self.root/'output/result.json')
        self.assertEqual(result['acceptance']['status'],'pending')
        self.assertEqual(result['payload']['units']['power'],'kW thermal')
        self.assertFalse(result['payload']['room_sensible_load_verified'])
        altered=copy.deepcopy(result)
        altered['payload']['terminals'][0]['minimum_flow_L_s']*=2
        with self.assertRaisesRegex(ValueError,'turndown'):validate(altered)
        altered=copy.deepcopy(result)
        altered['payload']['total_cooling_kW_thermal']*=2
        (self.root/'output/result.json').write_text(json.dumps(altered))
        with self.assertRaisesRegex(ValueError,'source replay'):verify_result(self.root/'output/result.json')

    def test_disabled_and_source_change(self):
        from bsa import classified_allocation, module_source
        from bsa.providers import air_allocation

        result=run(self.request,'bsa.classified-air-allocation',self.root/'disabled',disabled=True)
        self.assertIsNone(result['payload']);verify_result(self.root/'disabled/result.json')
        self.assertIs(air_allocation.execute, classified_allocation.execute)
        for name in ('providers/air_allocation.py', 'classified_allocation.py'):
            path = module_source(name)
            changed = copy.deepcopy(result)
            self.assertEqual(changed['inputs'].pop(str(path)), digest(path))
            (self.root / 'disabled/result.json').write_text(json.dumps(changed))
            with self.assertRaisesRegex(ValueError, 'omitted current method'):
                verify_result(self.root / 'disabled/result.json')
        run(self.request,'bsa.classified-air-allocation',self.root/'output')
        self.project.write_bytes(self.project.read_bytes()+b' ')
        with self.assertRaisesRegex(ValueError,'evidence changed'):verify_result(self.root/'output/result.json')

    def test_saved_report_rewrite_even_with_updated_hashes_rejects(self):
        result=run(self.request,'bsa.classified-air-allocation',self.root/'output')
        report=self.root/'output/analysis/allocation.json'
        data=json.loads(report.read_text());data['geometry_basis']='Invented source interpretation'
        report.write_text(json.dumps(data))
        result['artifacts']['analysis/allocation.json']=digest(report)
        result['payload']['report']['sha256']=digest(report)
        (self.root/'output/result.json').write_text(json.dumps(result))
        with self.assertRaisesRegex(ValueError,'source replay'):verify_result(self.root/'output/result.json')

    def test_contract_rejects_duplicate_ids_frame_and_unsafe_report_path(self):
        result=run(self.request,'bsa.classified-air-allocation',self.root/'output')
        for kind in ('id','frame','path'):
            payload=copy.deepcopy(result['payload'])
            if kind=='id':payload['terminals'][1]['id']=payload['terminals'][0]['id']
            elif kind=='frame':payload['coordinate_frame']['length_unit']='mm'
            else:payload['report']['path']='../escaped.json'
            with self.subTest(kind=kind),self.assertRaises(ValueError):validate(payload)

    def test_unsupported_runtime_is_unavailable(self):
        import importlib.metadata
        original=importlib.metadata.version
        with patch('importlib.metadata.version',side_effect=lambda name:'0' if name=='shapely' else original(name)):
            result=run(self.request,'bsa.classified-air-allocation',self.root/'unavailable')
        self.assertEqual(result['execution']['status'],'unavailable')
        self.assertIsNone(result['payload'])

    def test_workflow_provider_selection_exports_exact_downstream_input_and_gates(self):
        from bsa import module_source
        from bsa.workflow import execute,verify
        from bsa.delivery import context
        plan=json.loads(self.plan.read_text())
        allocation=next(t['id'] for t in plan['tasks'] if t['kind']=='air_allocation')
        selection={allocation:'bsa.classified-air-allocation'}
        legacy=execute(self.plan,self.root/'legacy')
        result=execute(self.plan,self.root/'selected',module_providers=selection)
        receipt = verify_result(self.root / 'selected' / allocation / 'module/result.json')
        for name in ('providers/air_allocation.py', 'classified_allocation.py'):
            path = module_source(name)
            self.assertEqual(receipt['inputs'][str(path)], digest(path))
        self.assertEqual(result['tasks'][allocation]['status'],'pass')
        for task in plan['tasks']:
            if task['kind'] in ('terminal_throw','duct_schedule'):
                self.assertEqual(result['tasks'][task['id']]['status'],legacy['tasks'][task['id']]['status'])
                self.assertEqual(result['tasks'][task['id']]['status'],'pass')
        self.assertEqual((self.root/'legacy'/allocation/'allocation.json').read_bytes(),(self.root/'selected'/allocation/'allocation.json').read_bytes())
        self.assertTrue(verify(self.root/'selected')['integrity_pass'])
        context(self.plan,self.root/'selected')
        saved = self.root / 'selected' / 'workflow.json'
        stripped = copy.deepcopy(result)
        del stripped['module_selection']['providers'][allocation]
        saved.write_text(json.dumps(stripped))
        self.assertFalse(verify(saved.parent)['integrity_pass'])
        with self.assertRaises(ValueError):
            context(self.plan, saved.parent)
        saved.write_text(json.dumps(result))
        disabled=execute(self.plan,self.root/'disabled-workflow',module_providers=selection,disabled_module_providers=['bsa.classified-air-allocation'])
        self.assertEqual(disabled['tasks'][allocation]['status'],'pending')
        self.assertFalse((self.root/'disabled-workflow'/allocation/'allocation.json').exists())
        for task in plan['tasks']:
            if task['kind'] in ('terminal_throw','duct_schedule'):
                self.assertEqual(disabled['tasks'][task['id']]['status'],'pending')
        context(self.plan,self.root/'disabled-workflow')
        with self.assertRaisesRegex(ValueError,'Compatible direct'):
            execute(self.plan,self.root/'wrong-provider',module_providers={allocation:'bsa.single-phase-circuits'})
        exported=self.root/'selected'/allocation/'allocation.json'
        exported.write_bytes(exported.read_bytes()+b' ')
        with self.assertRaisesRegex(ValueError,'export differs'):
            context(self.plan,self.root/'selected')

    def test_failed_allocation_module_does_not_execute_downstream(self):
        from bsa.workflow import execute
        from bsa.delivery import context
        plan=json.loads(self.plan.read_text())
        allocation=next(t['id'] for t in plan['tasks'] if t['kind']=='air_allocation')
        project=json.loads(self.project.read_text());project['turndown']=0
        self.project.write_text(json.dumps(project))
        result=execute(self.plan,self.root/'failed-workflow',module_providers={allocation:'bsa.classified-air-allocation'})
        self.assertEqual(result['tasks'][allocation]['status'],'fail')
        for task in plan['tasks']:
            if task['kind'] in ('terminal_throw','duct_schedule'):
                self.assertEqual(result['tasks'][task['id']]['status'],'pending')
        context(self.plan,self.root/'failed-workflow')
