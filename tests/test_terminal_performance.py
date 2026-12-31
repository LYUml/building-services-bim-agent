import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
from bsa.cli import digest
from bsa.terminal_performance import calculate,run
from tests import test_allocation_lookup as fixtures


class CatalogueBoundaryTests(unittest.TestCase):
    def test_catalogue_loads_without_the_electrical_engine_or_workflow(self):
        probe = """
import sys
sys.path.insert(0, "src")
from bsa import terminal_catalogue
forbidden = {"bsa.engine", "bsa.delivery", "bsa.terminal_performance", "bsa.workflow"}
assert forbidden.isdisjoint(sys.modules), forbidden.intersection(sys.modules)
assert not any(name.startswith("bsa.workflow_") for name in sys.modules)
"""
        subprocess.run([sys.executable, "-B", "-I", "-c", probe], check=True, cwd=Path(__file__).resolve().parents[1])

    def test_public_names_and_method_coverage(self):
        from bsa import engine, project_inputs, terminal_catalogue, terminal_throw, workflow, workflow_methods
        from bsa import spatial_terminal_performance, terminal_performance

        self.assertIs(engine.ProjectError, project_inputs.ProjectError)
        self.assertIs(workflow.ProjectError, project_inputs.ProjectError)
        self.assertIs(workflow.local_path, project_inputs.local_path)
        self.assertIs(terminal_performance.calculate, terminal_catalogue.calculate)
        self.assertIn(Path(project_inputs.__file__).resolve(), workflow_methods.method_paths())
        pins = spatial_terminal_performance.method_pins()
        for module in (terminal_catalogue, project_inputs, terminal_throw):
            path = Path(module.__file__).resolve()
            self.assertEqual(pins[str(path)], digest(path))
        self.assertNotIn(str(Path(terminal_performance.__file__).resolve()), pins)


class TerminalPerformanceTests(unittest.TestCase):
    def setUp(self):
        fixture=fixtures.AllocationLookupTests();fixture.setUp();self.addCleanup(fixture.temp.cleanup)
        self.fixture=fixture;self.root=fixture.root
        self.source=self.root/'manufacturer.txt';self.source.write_text('Synthetic original performance source')
        self.rows=[dict(flow_L_s=1,T025_m=1,static_pressure_Pa=1,total_pressure_Pa=2,NC=None,NC_qualifier='less than 10'),
            dict(flow_L_s=2000,T025_m=8,static_pressure_Pa=100,total_pressure_Pa=200,NC=40,NC_qualifier='catalogue value')]
        old=dict(source_sha256=digest(self.source),model='Synthetic terminal',rows=self.rows)
        (self.root/'catalogue.json').write_text(json.dumps(old))
        fixture.lookup['catalogue_sha256']=digest(self.root/'catalogue.json')
        fixture.run_plan('workflow')
        self.catalogue=self.root/'performance-catalogue.json';self.catalogue.write_text(json.dumps(old))
        self.settings=self.root/'settings.json';self.spec=dict(source=self.source.name,source_sha256=digest(self.source),
            catalogue=self.catalogue.name,catalogue_sha256=digest(self.catalogue),conditions='Synthetic no-damper condition <not verified>')
        self.save_settings()

    def save_settings(self):self.settings.write_text(json.dumps(self.spec))
    def execute(self):return run(self.root/'plan.json',self.root/'workflow','lookup',self.settings,self.root/'output')

    def test_analytical_pressure_interpolation_preserves_nc_reference_semantics(self):
        c=calculate(self.rows,1000.5)
        self.assertEqual(c['static_pressure_Pa'],50.5);self.assertEqual(c['total_pressure_Pa'],101)
        self.assertIsNone(c['NC']);self.assertEqual(c['nc_status'],'not_interpolated')
        self.assertIsNone(c['nc_catalogue_rows'][0]['NC']);self.assertEqual(c['nc_catalogue_rows'][0]['qualifier'],'less than 10')
        exact=calculate(self.rows,2000);self.assertEqual(exact['NC'],40);self.assertEqual(len(exact['nc_catalogue_rows']),1)

    def test_outside_not_clamped_and_invalid_pressure_rejected(self):
        for q in (.5,2001):
            c=calculate(self.rows,q);self.assertEqual(c['status'],'outside_catalogue');self.assertIsNone(c['static_pressure_Pa'])
        for key,value in (('total_pressure_Pa',0),('static_pressure_Pa',True),('NC',float('nan')),('NC_qualifier','')):
            rows=copy.deepcopy(self.rows);rows[0][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):calculate(rows,100)

    def test_inherited_flow_pairs_source_pins_and_html_escape(self):
        result=self.execute();self.assertEqual(len(result['terminals']),2)
        from bsa import terminal_catalogue, terminal_performance
        for path in terminal_catalogue.method_paths() | {Path(terminal_performance.__file__).resolve()}:
            self.assertEqual(result["inputs"][str(path)], digest(path))
        original=json.loads((self.root/'workflow/lookup/terminal-results.json').read_text())
        self.assertEqual(result['terminals'][0]['cases']['minimum']['flow_L_s'],original['terminals'][0]['directions']['east']['cases']['minimum']['flow_L_s'])
        self.assertIn(str(self.source),result['inputs']);self.assertFalse(result['fan_pressure_complete'])
        self.assertIn('&lt;not verified&gt;',(self.root/'output/index.html').read_text())
        with self.assertRaises(ValueError):self.execute()

    def test_changed_source_and_different_original_rows_reject_before_output(self):
        self.source.write_text('Changed source')
        with self.assertRaises(ValueError):self.execute()
        self.assertFalse((self.root/'output').exists())
        self.source.write_text('Synthetic original performance source')
        data=json.loads(self.catalogue.read_text());data['rows'][0]['T025_m']=2
        self.catalogue.write_text(json.dumps(data));self.spec['catalogue_sha256']=digest(self.catalogue);self.save_settings()
        with self.assertRaisesRegex(ValueError,'row differs'):self.execute()
        self.assertFalse((self.root/'output').exists())

    def test_mid_calculation_source_change_rejects(self):
        def change(*args):
            self.source.write_text('Changed during calculation')
            return calculate(*args)
        with patch('bsa.terminal_performance.calculate',side_effect=change),self.assertRaisesRegex(ValueError,'changed during'):
            self.execute()
        self.assertFalse((self.root/'output').exists())

    def test_settings_reject_absolute_paths_even_when_their_hash_matches(self):
        from bsa import project_inputs, terminal_catalogue

        self.spec["source"] = str(self.source.resolve())
        self.save_settings()
        with self.assertRaisesRegex(project_inputs.ProjectError, "relative paths"):
            terminal_catalogue.settings_inputs(self.settings)

    def test_failed_original_lookup_cannot_supply_operating_points(self):
        self.fixture.allocation['load_inputs']['cooling_allowance']['value']=20000
        self.fixture.run_plan('failed-workflow')
        with self.assertRaisesRegex(ValueError,'passing terminal lookup'):
            run(self.root/'plan.json',self.root/'failed-workflow','lookup',self.settings,self.root/'output')
        self.assertFalse((self.root/'output').exists())

    def test_source_document_correspondence_is_required(self):
        data=json.loads(self.catalogue.read_text());data['source_sha256']='wrong'
        self.catalogue.write_text(json.dumps(data));self.spec['catalogue_sha256']=digest(self.catalogue);self.save_settings()
        with self.assertRaisesRegex(ValueError,'same source document'):self.execute()
