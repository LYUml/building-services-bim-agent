import copy
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from bsa.workflow import validate_plan,verify,verify_legacy_bytes
from bsa.engine import ProjectError
ROOT=Path(__file__).resolve().parents[1]
CACHE=ROOT/'runs/public-brief-intake-v1/sources'


class ConceptMethodTests(unittest.TestCase):
    def test_source_plan_requires_exact_method_paths_only_for_successful_tasks(self):
        from bsa import module_source
        from bsa.source_refs import file_hash
        from bsa.workflow_methods import bim_method_paths

        with tempfile.TemporaryDirectory(dir=ROOT/'runs') as folder:
            root=Path(folder).resolve()
            plan=root/'plan.json';saved=root/'workflow.json'
            for kind,name in [('bim','ifc_concept_spaces.py'),('concept_facade','concept_facade.py')]:
                task=dict(id='geometry',kind=kind)
                plan.write_text(json.dumps(dict(tasks=[task],requirements=[])),encoding='utf-8')
                pins={str(p):file_hash(p) for p in bim_method_paths(task)}
                pins[str(plan)]=file_hash(plan)
                record=dict(kind=kind,status='pass')
                report=dict(source_plan=dict(path=str(plan),sha256=pins[str(plan)]),inputs=pins,
                            tasks=dict(geometry=record),requirements=[],artifact_hashes={})

                def check():
                    saved.write_text(json.dumps(report),encoding='utf-8')
                    return verify(root)

                self.assertTrue(check()['integrity_pass'])
                with self.assertRaisesRegex(ValueError, 'historical receipt'):
                    verify_legacy_bytes(root)
                method=module_source(name)
                sha=pins.pop(str(method))
                self.assertFalse(check()['integrity_pass'])
                alternate=root/name
                alternate.write_bytes(method.read_bytes())
                pins[str(alternate)]=sha
                self.assertIn(name,' '.join(check()['issues']))
                for status in ('pending','fail','unavailable'):
                    record['status']=status
                    self.assertTrue(check()['integrity_pass'])
                del report['source_plan']
                record['status']='pass'
                self.assertFalse(check()['integrity_pass'])
                legacy=verify_legacy_bytes(root)
                self.assertTrue(legacy['bytes_match'])
                self.assertNotIn('integrity_pass', legacy)
                self.assertIn('bytes only',legacy['scope'])
                alternate.write_bytes(alternate.read_bytes()+b' ')
                self.assertFalse(verify_legacy_bytes(root)['bytes_match'])
                report['bim_verification']='bsa.bim-source/1'
                self.assertIn('original workflow source plan',' '.join(check()['issues']))
                pins.clear()
                self.assertIn('original workflow source plan',' '.join(check()['issues']))
                report['bim_verification']='bsa.bim-source/99'
                self.assertIn('Unsupported BIM verification',' '.join(check()['issues']))


@unittest.skipUnless((CACHE/'assignment5.pdf').is_file(),'requires pinned public source cache')
class ConceptLayoutWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(dir=ROOT/'runs');cls.addClassCleanup(cls.temp.cleanup)
        cls.root=Path(cls.temp.name)/'case'
        cls.result=runpy.run_path(str(ROOT/'scripts/run_public_massing.py'))['run_workflow'](cls.root,CACHE)

    def test_native_layout_artifacts_and_sources_are_inventoried(self):
        from bsa import module_source
        from bsa.source_refs import file_hash

        report=json.loads((self.root/'workflow/workflow.json').read_text(encoding='utf-8'))
        self.assertEqual(report['bim_verification'],'bsa.bim-source/1')
        for name in ('bim.py','concept_spaces.py','ifc_concept_spaces.py','box_geometry.py','circular_geometry.py','concept_layout.py'):
            method=module_source(name)
            self.assertEqual(report['inputs'][str(method)],file_hash(method))
        self.assertEqual(self.result['pending_interpretation_tasks'],34)
        for label,count in [('compact',8),('slender',8),('stacked',16)]:
            artifact='concept-'+label+'/concept-layout/geometry-handoff.json'
            self.assertIn(artifact,report['artifact_hashes'])
            r=json.loads((self.root/'workflow'/artifact).read_text(encoding='utf-8'))
            self.assertEqual(len(r['draft_window_rectangles']),count)
            self.assertFalse(r['thermal_model_ready'])
            self.assertIn(str(self.root/(label+'-layout.json')),report['inputs'])
        self.assertTrue(verify(self.root/'workflow')['integrity_pass'])
        artifact=self.root/'workflow/concept-compact/concept-layout/geometry-handoff.json'
        original=artifact.read_bytes()
        try:
            artifact.write_bytes(original+b' ')
            self.assertFalse(verify(self.root/'workflow')['integrity_pass'])
        finally:artifact.write_bytes(original)

    def test_invalid_settings_and_nonconcept_scope_reject_before_execution(self):
        settings=self.root/'compact-layout.json';original=settings.read_bytes()
        try:
            row=json.loads(original)
            for key,value in [('window_wall_ratio',True),('source',''),('layout','invented')]:
                bad=copy.deepcopy(row);bad[key]=value
                settings.write_text(json.dumps(bad),encoding='utf-8')
                with self.assertRaises(ProjectError):validate_plan(self.root/'plan.json')
        finally:settings.write_bytes(original)
        project=self.root/'compact.json';original=project.read_bytes()
        try:
            row=json.loads(original);row['geometry_scope']='axis-aligned bounding envelopes'
            project.write_text(json.dumps(row),encoding='utf-8')
            with self.assertRaisesRegex(ProjectError,'concept BIM scope'):validate_plan(self.root/'plan.json')
        finally:project.write_bytes(original)

    def test_native_facade_and_preview_inherit_the_revised_model(self):
        report=json.loads((self.root/'workflow/workflow.json').read_text(encoding='utf-8'))
        for label,count in [('compact',8),('slender',8),('stacked',16)]:
            r=json.loads((self.root/'workflow'/('facade-'+label)/'facade.json').read_text(encoding='utf-8'))
            self.assertEqual(len(r['records']),count)
            self.assertTrue(r['original_records_preserved'])
            self.assertEqual(report['tasks']['facade-'+label]['status'],'pass')
            self.assertEqual(report['tasks']['facade-view-'+label]['status'],'pass')
            preview=json.loads((self.root/'workflow'/('facade-view-'+label)/'preview.json').read_text(encoding='utf-8'))
            self.assertEqual(preview['ifc_sha256'],r['ifc_sha256'])
        plan=self.root/'plan.json';original=plan.read_bytes()
        try:
            row=json.loads(original);task=next(t for t in row['tasks'] if t['kind']=='concept_facade');task['ifc']='replacement.ifc'
            plan.write_text(json.dumps(row),encoding='utf-8')
            with self.assertRaisesRegex(ProjectError,'replacement fields'):validate_plan(plan)
        finally:plan.write_bytes(original)

    def test_native_producer_mutation_blocks_following_consumers(self):
        from unittest.mock import patch
        from bsa.concept_facade import run as native
        from bsa.workflow import execute
        def corrupt(ifc,*args):
            result=native(ifc,*args)
            path=Path(ifc);path.write_bytes(path.read_bytes()+b' ')
            return result
        out=self.root/'changed-producer'
        with patch('bsa.concept_facade.run',side_effect=corrupt):r=execute(self.root/'plan.json',out)
        self.assertEqual(r['tasks']['facade-compact']['status'],'fail')
        self.assertIn('concept producer artifacts changed',r['tasks']['facade-compact']['scope'])
        self.assertFalse((out/'facade-view-compact').exists())
        self.assertFalse(r['design_accepted'])
