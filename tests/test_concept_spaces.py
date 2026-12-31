import copy
import json
from pathlib import Path
import runpy
import tempfile
import unittest
import ifcopenshell
from bsa.bim import run,validate
from bsa.concept_spaces import inspect_spaces
from bsa.engine import ProjectError
ROOT=Path(__file__).resolve().parents[1]

class ConceptSpaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(dir=ROOT/'runs');cls.addClassCleanup(cls.temp.cleanup);cls.root=Path(cls.temp.name)
        cls.driver=runpy.run_path(str(ROOT/'scripts/run_public_massing.py'))
        cls.decisions=json.loads((ROOT/'benchmarks/mit-4401-2018/massing-decisions.json').read_text(encoding='utf-8'))
        cls.result=cls.driver['run'](cls.root/'concepts')

    def source(self,label='compact'):return json.loads((self.root/'concepts'/(label+'.json')).read_text(encoding='utf-8'))

    def test_actual_variants_have_native_area_storeys_and_no_fabricated_MEP(self):
        for label,row in self.result['variants'].items():
            model=ifcopenshell.open(str(self.root/'concepts'/label/'model.ifc'))
            spaces=inspect_spaces(model,self.source(label))
            self.assertEqual(sum(r['gross_footprint_area_m2'] for r in spaces),3500.)
            self.assertEqual(len(model.by_type('IfcBuildingStorey')),row['space_count'])
            self.assertEqual(len(model.by_type('IfcDistributionElement')),0);self.assertTrue(row['model_checks_pass'])
        self.assertFalse(self.result['design_accepted'])
        a=ifcopenshell.open(str(self.root/'concepts/compact/model.ifc'));b=ifcopenshell.open(str(self.root/'concepts/slender/model.ifc'))
        self.assertEqual({o.Name:o.GlobalId for o in a.by_type('IfcSpace')},{o.Name:o.GlobalId for o in b.by_type('IfcSpace')})

    def test_saved_geometry_and_storey_tampering_reject(self):
        for mode in ('geometry','level','source','storey_id','storey_source','storey_placement','duplicate','missing'):
            m=ifcopenshell.open(str(self.root/'concepts/compact/model.ifc'));obj=m.by_type('IfcSpace')[0]
            if mode=='duplicate':obj.Name=m.by_type('IfcSpace')[1].Name
            if mode=='missing':obj.Name='undeclared'
            if mode=='geometry':obj.ObjectPlacement.RelativePlacement.Location.Coordinates=(1.,0.,0.)
            if mode=='level':m.by_type('IfcBuildingStorey')[0].Elevation=99.
            if mode=='storey_id':m.by_type('IfcBuildingStorey')[0].GlobalId=ifcopenshell.guid.new()
            if mode=='source':obj.GlobalId=ifcopenshell.guid.new()
            if mode=='storey_placement':m.by_type('IfcBuildingStorey')[0].ObjectPlacement.RelativePlacement.Location.Coordinates=(0.,0.,99.)
            if mode=='storey_source':
                data=__import__('ifcopenshell.util.element',fromlist=['get_psets']).get_psets(m.by_type('IfcBuildingStorey')[0])['BSA_DesignInputs']
                prop=next(p for p in m.by_id(data['id']).HasProperties if p.Name=='Source')
                prop.NominalValue.wrappedValue='fabricated source'
            with self.subTest(mode=mode),self.assertRaises(ProjectError):inspect_spaces(m,self.source())

    def test_source_overlap_mismatched_levels_and_fake_MEP_reject(self):
        for mode in ('overlap','height','mep','basis'):
            p=self.source()
            if mode=='overlap':p['spaces'].append(dict(p['spaces'][0],id='duplicate-volume'))
            if mode=='height':p['spaces'][0]['size_m'][2]=3.
            if mode=='mep':p['systems']=[dict(id='fake',predefined_type='AIRCONDITIONING',source='design')]
            if mode=='basis':p['floor_area_basis']='net usable'
            with self.subTest(mode=mode),self.assertRaises(ProjectError):validate(p)
            with self.subTest(saved=mode),self.assertRaises(ProjectError):inspect_spaces(self.root/'concepts/compact/model.ifc',p)

    def test_completed_provider_requires_original_method_paths_and_native_report(self):
        from bsa import module_source,modules
        from bsa.source_refs import file_hash

        project=self.root/'concepts/compact.json'
        request=json.loads((ROOT/'examples/modular/authoring.json').read_bytes())
        request['sources']['project']=dict(path='concepts/compact.json',sha256=file_hash(project))
        path=self.root/'request.json';path.write_text(json.dumps(request),encoding='utf-8')
        out=self.root/'provider'
        result=modules.run(path,'ifcopenshell.bim-authoring',out)
        self.assertEqual(result['execution']['status'],'completed')
        saved=out/'result.json'
        self.assertEqual(modules.verify_result(saved),result)
        for name in ('bim.py','box_geometry.py','ifc_concept_spaces.py'):
            original=module_source(name)
            self.assertEqual(result['inputs'][str(original)],file_hash(original))
            for substitute in (False,True):
                changed=copy.deepcopy(result)
                sha=changed['inputs'].pop(str(original))
                if substitute:
                    alias=self.root/name
                    alias.write_bytes(original.read_bytes())
                    changed['inputs'][str(alias)]=sha
                saved.write_text(json.dumps(changed),encoding='utf-8')
                with self.subTest(name=name,substitute=substitute),self.assertRaisesRegex(ValueError,'method evidence'):
                    modules.verify_result(saved)
        result['payload']['geometry_scope']='unrelated geometry'
        saved.write_text(json.dumps(result),encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'saved report'):modules.verify_result(saved)

    def test_old_MEP_scope_still_requires_real_system_device_inputs(self):
        p=self.source();p['geometry_scope']='axis-aligned bounding envelopes'
        with self.assertRaisesRegex(ProjectError,'nonempty'):validate(p)

    def test_saved_thermal_geometry_handoff_reconciles_contacts_and_targets(self):
        expected={'compact':(1190.,1750.,1),'slender':(1330.,1750.,1),'stacked':(1680.,875.,3)}
        for label,(walls,roof,count) in expected.items():
            r=json.loads((self.root/'concepts'/label/'geometry-handoff.json').read_text(encoding='utf-8'))
            self.assertEqual(r['exterior_vertical_face_area_m2'],walls)
            self.assertEqual(r['exposed_top_face_area_m2'],roof)
            self.assertEqual(r['exposed_bottom_face_area_m2'],roof)
            self.assertEqual(len(r['adjacency']),count)
            self.assertAlmostEqual(r['target_glazed_area_m2'],walls*.4)
            self.assertAlmostEqual(r['draft_window_area_m2'],walls*.4)
            self.assertEqual(len(r['draft_window_rectangles']),4*len(r['geometry']['spaces']))
            self.assertFalse(r['glazing_selected'])
            self.assertEqual(r['modeled_window_area_m2'],0)
            self.assertFalse(r['thermal_model_ready']);self.assertFalse(r['design_accepted'])
            self.assertEqual(r['ifc_sha256'],self.result['variants'][label]['ifc_sha256'])

    def test_handoff_rejects_changed_native_geometry(self):
        m=ifcopenshell.open(str(self.root/'concepts/compact/model.ifc'))
        m.by_type('IfcSpace')[0].ObjectPlacement.RelativePlacement.Location.Coordinates=(2.,0.,0.)
        path=self.root/'changed.ifc';m.write(str(path))
        with self.assertRaises(ProjectError):self.driver['geometry_handoff'](path,self.source(),.4)

    def test_geometric_window_draft_cannot_pass_as_glazed_thermal_input(self):
        from bsa.thermal_windows import validate
        r=json.loads((self.root/'concepts/compact/geometry-handoff.json').read_text(encoding='utf-8'))
        windows=[{k:v for k,v in w.items() if k!='vertices_m'} for w in r['draft_window_rectangles']]
        zones=[s['thermal_id'] for s in r['geometry']['spaces']]
        validate(windows,zone_ids=zones,require_glazing=False)
        with self.assertRaises(ProjectError):validate(windows,zone_ids=zones)
        windows[0]['width_m']=1000
        spaces=[dict(id=s['thermal_id'],origin_m=s['origin_m'],size_m=s['size_m']) for s in r['geometry']['spaces']]
        with self.assertRaises(ProjectError):validate(windows,spaces,require_glazing=False)
