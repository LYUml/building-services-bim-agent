import csv
import json
from pathlib import Path
import tempfile
import unittest
from bsa.cli import digest
from bsa.modules import verify_result
from bsa.workflow import execute
from bsa.workflow_status import diagnose
from bsa.delivery import context
from bsa.module_contract import validate

ROOT=Path(__file__).resolve().parents[1]


class ModularAirBudgetTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=ROOT/'runs');self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        for name in ('modular-analysis-plan.json','modular/air-budget.json','modular/air-budget-brief.md','rectangular-air/project.json'):
            dest=self.root/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes((ROOT/'examples'/name).read_bytes())
        self.plan=self.root/'modular-analysis-plan.json'

    def pressure(self,value):
        path=self.root/'rectangular-air/project.json';p=json.loads(path.read_text());p['supply']['total_pressure_pa']=value;path.write_text(json.dumps(p))
        request=self.root/'modular/air-budget.json';data=json.loads(request.read_text());data['sources']['project']['sha256']=digest(path);request.write_text(json.dumps(data))

    def test_actual_budget_preserves_units_raw_report_and_unaccepted_design(self):
        out=self.root/'pass';r=execute(self.plan,out);m=verify_result(out/'budget/result.json')
        self.assertEqual(r['tasks']['budget']['status'],'pass');self.assertEqual(m['execution']['status'],'completed')
        self.assertEqual(m['payload']['units'],dict(flow='m3/s',pressure='Pa',velocity='m/s'))
        self.assertAlmostEqual(m['payload']['supply_flow_m3_s'],.5);self.assertFalse(m['payload']['geometry_bound'])
        self.assertTrue((out/'budget/analysis/segments.csv').is_file());self.assertFalse(r['design_accepted'])

    def test_rehashed_budget_must_replay_declared_network_and_keep_original_roles(self):
        from bsa import module_source

        out = self.root / 'replay'
        execute(self.plan, out)
        folder = out / 'budget'
        receipt = folder / 'result.json'
        saved = {p: p.read_bytes() for p in folder.rglob('*') if p.is_file()}
        report = folder / 'analysis/network.json'
        manifest = report.with_name('manifest.json')
        for case in ('pressure', 'omitted node', 'acceptance', 'report path', 'return code', 'method'):
            with self.subTest(case=case):
                result = json.loads(saved[receipt])
                payload = result['payload']
                if case == 'method':
                    result['inputs'].pop(str(module_source('rectangular_network.py')))
                elif case == 'return code':
                    (folder / 'process.json').write_text(json.dumps(dict(returncode=False)))
                elif case == 'report path':
                    (folder / 'provider.stdout.txt').write_bytes(saved[report])
                    payload['report']['path'] = 'provider.stdout.txt'
                else:
                    data = json.loads(saved[report])
                    if case == 'pressure':
                        data['required_source_total_pressure_pa'] += 123
                        payload['required_source_total_pressure_pa'] = data['required_source_total_pressure_pa']
                    elif case == 'omitted node':
                        data['nodes'].pop()
                    else:
                        data['design_accepted'] = 0
                    report.write_text(json.dumps(data, indent=2))
                    payload['report']['sha256'] = digest(report)
                    meta = json.loads(saved[manifest])
                    meta['artifacts']['network.json'] = digest(report)
                    manifest.write_text(json.dumps(meta))
                result['artifacts'] = {k: digest(folder / k) for k in result['artifacts']}
                receipt.write_text(json.dumps(result))
                try:
                    with self.assertRaises(ValueError):
                        verify_result(receipt)
                finally:
                    for path, original in saved.items():
                        path.write_bytes(original)
        self.assertEqual(verify_result(receipt), json.loads(saved[receipt]))

    def test_analysis_preserves_csv_dialect_and_supports_both_text_line_endings(self):
        from bsa import rectangular_network
        from bsa.air_budget_evidence import verify_analysis

        path = self.root / 'rectangular-air/project.json'
        data = json.loads(path.read_bytes())
        data['name'] = 'A<&\nB \u03a9'
        data['segments'][0]['id'] = 'quoted, "duct"'
        path.write_text(json.dumps(data))
        out = self.root / 'portable'
        result = rectangular_network.run(path, out)
        csv_path = out / 'segments.csv'
        with (self.root / 'expected.csv').open('w', encoding='utf-8', newline='') as text:
            writer = csv.DictWriter(text, fieldnames=list(result['segments'][0]))
            writer.writeheader()
            writer.writerows(result['segments'])
        self.assertEqual(csv_path.read_bytes(), (self.root / 'expected.csv').read_bytes())
        self.assertIn(b'"quoted, ""duct"""', csv_path.read_bytes())
        html = out / 'report.html'
        self.assertIn('A&lt;&amp;\nB \u03a9', html.read_text(encoding='utf-8'))
        manifest = out / 'manifest.json'

        def rehash():
            meta = json.loads(manifest.read_bytes())
            meta['artifacts'] = {k: digest(out / k) for k in meta['artifacts']}
            manifest.write_text(json.dumps(meta))

        for newline in ('\n', '\r\n'):
            for document in (html, out / 'network.json'):
                document.write_text(document.read_text(encoding='utf-8'), encoding='utf-8', newline=newline)
            rehash()
            self.assertEqual(verify_analysis(out, data, digest(path)), result)
        for document, changed in ((csv_path, csv_path.read_bytes().replace(b'\r\n', b'\n')),
                                   (html, html.read_bytes() + b' ')):
            with self.subTest(document=document.name):
                original = document.read_bytes()
                document.write_bytes(changed)
                rehash()
                with self.assertRaisesRegex(ValueError, document.name):
                    verify_analysis(out, data, digest(path))
                document.write_bytes(original)

    def test_completed_failed_pressure_blocks_review_and_rejects_false_workflow_pass(self):
        self.pressure(0);out=self.root/'low';r=execute(self.plan,out);m=verify_result(out/'budget/result.json')
        self.assertEqual(m['execution']['status'],'completed');self.assertEqual(m['payload']['status'],'fail')
        self.assertEqual(r['tasks']['budget']['status'],'fail');self.assertEqual(r['tasks']['review']['status'],'pending')
        d=diagnose(self.plan,out);self.assertIn('failed declared numerical checks',d['actions'][0]['next_action'])
        self.assertEqual(d['tasks'][0]['module_state']['numerical_result']['status'],'fail')
        r['tasks']['budget']['status']='pass'
        for row in r['requirements']:
            if row['task']=='budget':row['execution_status']='pass'
        (out/'workflow.json').write_text(json.dumps(r))
        with self.assertRaisesRegex(ValueError,'contradicts retained module'):context(self.plan,out)

    def test_disabled_analysis_and_invalid_domain_input_are_distinct(self):
        out=self.root/'disabled';r=execute(self.plan,out,disabled_module_providers=['fluids.rectangular-air-budget'])
        self.assertEqual(r['tasks']['budget']['status'],'pending');self.assertIsNone(verify_result(out/'budget/result.json')['payload'])
        path=self.root/'rectangular-air/project.json';p=json.loads(path.read_text());p['segments'][0]['width_m']=0;path.write_text(json.dumps(p))
        request=self.root/'modular/air-budget.json';data=json.loads(request.read_text());data['sources']['project']['sha256']=digest(path);request.write_text(json.dumps(data))
        out=self.root/'invalid';r=execute(self.plan,out);m=verify_result(out/'budget/result.json')
        self.assertEqual(m['execution']['status'],'failed');self.assertIsNone(m['payload']);self.assertEqual(r['tasks']['budget']['status'],'fail')

    def test_common_check_forgery_and_wrong_units_reject(self):
        self.pressure(0);out=self.root/'forgery';execute(self.plan,out);path=out/'budget/result.json';r=json.loads(path.read_text())
        r['payload']['status']='pass'
        with self.assertRaises(ValueError):validate(r)
        r['payload']['checks']={k:True for k in r['payload']['checks']};path.write_text(json.dumps(r))
        with self.assertRaisesRegex(ValueError,'retained engine result'):verify_result(path)
        r['payload']['units']['pressure']='kW'
        with self.assertRaises(ValueError):validate(r)
