from copy import deepcopy
import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

from bsa.cli import digest
from bsa.hvac_project import ROOT, create, load, run
from bsa.native_cad import DEFAULT_EXE


@unittest.skipUnless(os.environ.get('BSA_TEST_AUTOCAD') == '1' and DEFAULT_EXE.is_file()
                     and Path('C:/Windows/Fonts/arial.ttf').is_file(), 'requires local AutoCAD and report font')
class NativeTerminalDeliveryTests(unittest.TestCase):
    def run_fixture(self, **control):
        from bsa.hvac_package_access import run as run_package

        directory = tempfile.TemporaryDirectory(dir=ROOT/'runs')
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        build = runpy.run_path(str(ROOT/'examples/hvac-package/build_inputs.py'))['build']
        plan = build(root/'inputs', **control)
        config, output = root/'project.json', root/'package'
        create(plan, config, terminal_review=plan.parent/'review.json')
        result = run_package(config, output, font='C:/Windows/Fonts/arial.ttf', autocad=DEFAULT_EXE)
        workflow = json.loads((output/'workflow/workflow.json').read_bytes())
        self.assertEqual(workflow['tasks']['native']['status'], 'pass')
        self.assertTrue(result['integrity_pass'])
        return output, result

    def test_native_terminal_connection_faults_block_design_reports(self):
        for control, diagnostic in [('displaced_endpoint_control', '0.25 m from T1'),
                                    ('wrong_peer_control', 'declared VAV centres: VB'),
                                    ('missing_connection_control', 'saved lines at terminal T1: none')]:
            with self.subTest(control=control):
                output, result = self.run_fixture(**{control: True})
                self.assertEqual(result['terminal_review_gate'], 'blocked')
                self.assertIn(diagnostic, result['stage_errors']['terminal_review'])
                for name in ('report', 'report-pdf', 'terminal-review.json'):
                    self.assertFalse((output/name).exists())

    def test_native_aligned_terminal_allows_design_reports(self):
        output, result = self.run_fixture()
        self.assertEqual(result['terminal_review_gate'], 'passed')
        self.assertEqual(result['status'], 'review_required')
        self.assertFalse(result['design_accepted'])
        for name in ('report/HVAC System Design.html', 'report-pdf/HVAC System Design.pdf', 'terminal-review.json'):
            self.assertTrue((output/name).is_file(), name)
        review = json.loads((output/'terminal-review.json').read_bytes())
        routes = [route for group in review['groups'] for route in group['routes']]
        self.assertEqual(len(routes), 4)
        for route in routes:
            for field in ('vav_endpoint_gap_m', 'terminal_endpoint_gap_m'):
                self.assertLessEqual(route[field], review['correspondence_tolerance_m'])
        report = json.loads((output/'report/report.json').read_bytes())
        self.assertIn('maximum drawn flex-to-symbol endpoint gap', report['terminal_connection_summary'])
        self.assertIn('maximum drawn rigid duct junction gap', report['terminal_connection_summary'])
        self.assertIn('report_pdf', result['stages'])

        from bsa.hvac_report import run as render_report
        endpoint_fields = ('saved_vav_endpoint_m', 'saved_terminal_endpoint_m')
        for field in ('terminal_endpoint_gap_m', *endpoint_fields, 'rigid_node_maximum_gaps_m'):
            with self.subTest(altered_field=field):
                altered = deepcopy(review)
                route = altered['groups'][0]['routes'][0]
                if field == 'rigid_node_maximum_gaps_m':
                    gaps = altered[field]
                    node = next(iter(gaps))
                    gaps[node] += 0.25
                elif field in endpoint_fields:
                    route[field][0] += 0.25
                else:
                    route[field] = review['correspondence_tolerance_m'] / 2
                altered_review = output.parent/'altered-terminal-review.json'
                altered_review.write_text(json.dumps(altered), encoding='utf-8')
                with self.assertRaisesRegex(ValueError, 'Terminal review differs from saved geometry'):
                    render_report(output/'workflow', output.parent/'altered-report', terminal_review=altered_review)
                self.assertFalse((output.parent/'altered-report').exists())

        for route in routes:
            for field in endpoint_fields:
                del route[field]
        del review['rigid_node_maximum_gaps_m']
        legacy_review = output.parent/'legacy-terminal-review.json'
        legacy_review.write_text(json.dumps(review), encoding='utf-8')
        legacy_output = output.parent/'legacy-report'
        render_report(output/'workflow', legacy_output, terminal_review=legacy_review)
        restored = json.loads((legacy_output/'report.json').read_bytes())
        self.assertEqual(restored['terminal_connection_summary'], report['terminal_connection_summary'])


class HVACProjectTests(unittest.TestCase):
    def test_review_layer_alias_rejects_before_workflow(self):
        from bsa.hvac_package import run as build_package

        review = self.plan.parent/'review.json'
        settings = json.loads(review.read_bytes())
        settings['layers']['vav'] = settings['layers']['flex'].lower()
        review.write_text(json.dumps(settings), encoding='utf-8')
        output = self.root/'aliased-review'
        with patch('bsa.hvac_package.execute') as execute:
            with self.assertRaisesRegex(ValueError, 'Four distinct nonempty review layers'):
                build_package(self.plan, output, font='unused', terminal_review=review)
        execute.assert_not_called()
        self.assertFalse(output.exists())

    def test_stale_project_reports_existing_drift_recovery_without_writing(self):
        self.create()
        data=json.loads(self.configuration.read_text())
        method=next(name for name in data['input_hashes'] if (self.configuration.parent/name).resolve()==ROOT/'src/bsa/_air/hvac_project.py')
        data['input_hashes'][method]='0'*64
        self.configuration.write_text(json.dumps(data))
        before=self.configuration.read_bytes()
        with patch('bsa.hvac_project.hvac_package.run') as engine:
            with self.assertRaisesRegex(ValueError,'project inputs unchanged; tool-only drift') as caught:
                run(self.configuration,self.root/'blocked-tool',font='unused')
            engine.assert_not_called()
        self.assertIn('python -m bsa.hvac_refresh inspect',str(caught.exception))
        self.assertIn('hvac_project.py',str(caught.exception))
        self.assertEqual(before,self.configuration.read_bytes())
        self.assertFalse((self.root/'blocked-tool').exists())

    def test_missing_project_source_is_actionable_and_never_refreshes(self):
        self.create()
        data=json.loads(self.configuration.read_text())
        source=next((self.configuration.parent/name).resolve() for name in data['input_hashes'] if name.endswith('source.dxf'))
        source.unlink()
        before=self.configuration.read_bytes()
        with patch('bsa.hvac_project.hvac_package.run') as engine:
            with self.assertRaisesRegex(ValueError,'project inputs changed or missing; source review required') as caught:
                run(self.configuration,self.root/'blocked-data',font='unused')
            engine.assert_not_called()
        self.assertIn('source.dxf',str(caught.exception))
        self.assertEqual(before,self.configuration.read_bytes())
        self.assertFalse((self.root/'blocked-data').exists())

    def test_host_provider_options_reach_package_and_invalid_selection_creates_no_output(self):
        from bsa.workflow_modules import parse_provider_options
        from bsa.hvac_package import run as package_run
        selected=parse_provider_options(['allocation=bsa.classified-air-allocation'])
        for invalid in (['bad'],['=x'],['a='],['a=x','a=y']):
            with self.assertRaises(ValueError):parse_provider_options(invalid)
        self.create()
        def package(plan,output,**kwargs):
            self.assertEqual(kwargs['module_providers'],selected)
            self.assertEqual(kwargs['disabled_module_providers'],['bsa.classified-air-allocation'])
            output.mkdir();(output/'package.json').write_text('{}')
            return dict(status='review_required',module_selection=dict(providers=selected))
        with patch('bsa.hvac_project.hvac_package.run',side_effect=package):
            receipt=run(self.configuration,self.root/'selected-host',font='host font',module_providers=selected,disabled_module_providers=['bsa.classified-air-allocation'])
        self.assertEqual(receipt['module_selection']['providers'],selected)
        output=self.root/'wrong-host'
        with self.assertRaisesRegex(ValueError,'Compatible direct'):
            package_run(self.plan,output,font='not-needed',module_providers={'allocation':'bsa.single-phase-circuits'})
        self.assertFalse(output.exists())

    def test_requirements_inventory_is_pinned_and_changed_inventory_rejects(self):
        from bsa.project_start import start
        brief = self.root/'raw-brief.md'
        brief.write_text('Calculate ventilation and produce editable drawings.')
        result = start(brief, self.root/'intake')
        plan = self.root/'intake'/result['effective_plan']
        inventory = self.root/'intake'/result['requirements_module']['result']
        create(plan, self.configuration, requirements_result=inventory)
        files, _, pins = load(self.configuration)
        self.assertEqual(files['requirements_result'], inventory.resolve())
        self.assertIn(inventory.resolve(), pins)
        from bsa.hvac_package import run as package_run
        other_plan = plan.with_name('same-bytes-other-plan.json')
        other_plan.write_bytes(plan.read_bytes())
        denied_output = self.root/'wrong-plan-package'
        with self.assertRaisesRegex(ValueError, 'exact execution plan'):
            package_run(other_plan, denied_output, font='not-needed', requirements_result=inventory)
        self.assertFalse(denied_output.exists())
        def bound_package(plan_arg, output, **kwargs):
            self.assertEqual(kwargs['requirements_result'], inventory.resolve())
            output.mkdir()
            (output/'package.json').write_text('{}')
            return {'status': 'review_required'}
        with patch('bsa.hvac_project.hvac_package.run', side_effect=bound_package):
            receipt = run(self.configuration, self.root/'bound-package', font='host font')
        self.assertIn(str(inventory.resolve()), receipt['input_hashes'])
        with patch('bsa.hvac_project.hvac_package.run') as package:
            inventory.write_bytes(inventory.read_bytes()+b' ')
            with self.assertRaisesRegex(ValueError, 'source changed'):
                run(self.configuration, self.root/'changed-inventory', font='host font')
            package.assert_not_called()

    def test_external_configuration_requires_same_host_workspace_on_reload(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            with patch.dict(os.environ, {'BSA_PROJECT_ROOT': str(root)}):
                plan = runpy.run_path(str(ROOT/'examples/hvac-package/build_inputs.py'))['build'](root/'inputs')
                configuration = root/'project.json'
                data = create(plan, configuration)
                self.assertEqual(data['schema'], 'bsa.hvac_project/2')
                self.assertEqual(data['files'], {'plan': 'inputs/plan.json'})
                self.assertEqual(data['method_hashes']['src/bsa/_platform/workspace.py'],
                                 digest(ROOT / 'src/bsa/_platform/workspace.py'))
                for name in (*data['input_hashes'], *data['method_hashes']):
                    self.assertFalse(Path(name).anchor or '..' in Path(name).parts)
                files, _, pins = load(configuration)
                self.assertEqual(files['plan'], plan)
                self.assertIn(plan.parent/'source.dxf', pins)
                self.assertIn(ROOT/'src/bsa/_platform/workspace.py', pins)
                with self.assertRaisesRegex(ValueError, 'host-selected'):
                    create(plan, root.parent/'unselected-bsa-project.json')
            with patch.dict(os.environ, {'BSA_PROJECT_ROOT': ''}):
                with self.assertRaisesRegex(ValueError, 'host-selected'):
                    load(configuration)
                with self.assertRaisesRegex(ValueError, 'host-selected'):
                    create(plan, self.root/'external-denied.json')
            with patch.dict(os.environ, {'BSA_PROJECT_ROOT': str(root)}):
                (plan.parent/'source.dxf').write_bytes(b'changed source')
                with self.assertRaisesRegex(ValueError, 'source changed'):
                    load(configuration)

    def test_external_snapshot_rejects_aliases_and_paths_outside_their_own_roots(self):
        from bsa import hvac_refresh, source_refs

        method = ROOT / 'src/bsa/_platform/workspace.py'
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, BSA_PROJECT_ROOT=folder), \
                patch('bsa.hvac_project.method_inputs', return_value={method}):
            root = Path(folder).resolve()
            plan = runpy.run_path(str(ROOT / 'examples/hvac-package/build_inputs.py'))['build'](root / 'inputs')
            config = root / 'project.json'
            data = create(plan, config)

            def reject(candidate):
                config.write_text(json.dumps(candidate), encoding='utf-8')
                for operation in (load, hvac_refresh.inspect):
                    with self.assertRaises(ValueError):
                        operation(config)

            for name in ('../outside.py', 'src/bsa/../scripts/example.py', 'src//bsa/test.py',
                         'C:/tool.py', '//host/share/tool.py', r'scripts\alias.py', 'scripts/a.py:stream',
                         'examples/hvac-package/build_inputs.py', 'contracts/wrong.py'):
                with self.subTest(method=name):
                    reject(dict(data, method_hashes={name: digest(method)}))
            for name in ('inputs/../inputs/plan.json', '../outside.json', 'C:other.json', r'\other.json'):
                with self.subTest(project=name):
                    reject(dict(data, files={'plan': name}))
            with patch('bsa.hvac_project.workspace_path', return_value=method):
                reject(dict(data, method_hashes={'src/bsa/_platform/alias.py': digest(method)}))
            reject(dict(data, method_hashes={}))
            reject(dict(data, workspace=str(ROOT)))
            with self.assertRaises(ValueError):
                source_refs.resolve_reference(dict(workspace='tool', path='src/bsa/_platform/workspace.py',
                                                   sha256='0' * 64))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT/'runs')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.plan = runpy.run_path(str(ROOT/'examples/hvac-package/build_inputs.py'))['build'](self.root/'inputs')
        self.configuration = self.root/'project.json'

    def create(self):
        return create(self.plan, self.configuration, terminal_review=self.plan.parent/'review.json',
                      junction_review_native_task='native', system_paths_native_task='native')

    def test_source_inventory_settings_handoff_and_receipt(self):
        data = self.create()
        self.assertEqual(data['schema'], 'bsa.hvac_project')
        self.assertNotIn('method_hashes', data)
        files, selectors, pins = load(self.configuration)
        self.assertIn(self.plan.parent/'source.dxf', pins)
        self.assertIn(self.plan.parent/'brief.md', pins)
        self.assertIn(self.plan.parent/'catalogue.json', pins)
        self.assertIn(ROOT/'src/bsa/_air/hvac_project.py',pins)
        self.assertIn(ROOT/'src/bsa/_air/air_allocation.py',pins)
        self.assertIn(ROOT/'scripts/water_saved_graph.py',pins)
        self.assertIn(ROOT/'contracts/modules/request-v1.json',pins)
        self.assertEqual(selectors['system_paths_native_task'], 'native')
        output = self.root/'package'
        def package(plan, out, **kwargs):
            self.assertEqual(plan, self.plan)
            self.assertEqual(kwargs['terminal_review'], self.plan.parent/'review.json')
            self.assertEqual(kwargs['junction_review_native_task'], 'native')
            self.assertEqual(kwargs['system_paths_native_task'], 'native')
            self.assertEqual(kwargs['autocad'], 'Explicit host runtime')
            out.mkdir(); result = dict(status='review_required', design_accepted=False)
            (out/'package.json').write_text(json.dumps(result))
            return result
        # Plumbing only; mocked execution does not claim a native CAD/PDF run.
        with patch('bsa.hvac_project.hvac_package.run', side_effect=package):
            receipt = run(self.configuration, output, font='Explicit host font', autocad='Explicit host runtime')
        self.assertEqual(receipt['package_sha256'], digest(output/'package.json'))
        self.assertEqual(receipt['configuration_sha256'], digest(self.configuration))
        self.assertFalse(receipt['design_accepted'])
        with self.assertRaisesRegex(ValueError, 'existing files'): self.create()
        omitted = self.root/'omitted.json'
        create(self.plan, omitted)
        self.assertTrue(all(v is None for v in load(omitted)[1].values()))

    def test_changed_source_and_incomplete_inventory_reject_before_execution(self):
        original = self.create()
        for relative in ('source.dxf', 'review.json', 'catalogue.json'):
            source = self.plan.parent/relative; raw = source.read_bytes()
            source.write_bytes(raw+b' ')
            with patch('bsa.hvac_project.hvac_package.run') as package:
                with self.assertRaisesRegex(ValueError, 'source changed'):
                    run(self.configuration, self.root/'changed', font='host font')
                package.assert_not_called()
            source.write_bytes(raw)
        changed = json.loads(json.dumps(original))
        key = next(k for k in changed['input_hashes'] if k.endswith('source.dxf'))
        changed['input_hashes'].pop(key)
        self.configuration.write_text(json.dumps(changed))
        with self.assertRaisesRegex(ValueError, 'Complete current'): load(self.configuration)

    def test_method_change_and_added_method_require_a_new_configuration(self):
        method=self.root/'worker.py';method.write_text('original method')
        with patch('bsa.hvac_project.method_inputs',return_value={method}):
            self.create();method.write_text('changed method')
            with patch('bsa.hvac_project.hvac_package.run') as package:
                with self.assertRaisesRegex(ValueError,'source changed'):run(self.configuration,self.root/'changed',font='host font')
                package.assert_not_called()
            method.write_text('original method');extra=self.root/'added.py';extra.write_text('new method')
            with patch('bsa.hvac_project.method_inputs',return_value={method,extra}):
                with self.assertRaisesRegex(ValueError,'Complete current'):load(self.configuration)

    def test_method_addition_during_execution_keeps_receipt_absent(self):
        method=self.root/'worker.py';method.write_text('original method');methods={method}
        with patch('bsa.hvac_project.method_inputs',side_effect=lambda:set(methods)):
            self.create()
            def package(plan,out,**kwargs):
                out.mkdir();(out/'package.json').write_text('{}');extra=self.root/'new.py';extra.write_text('added during execution');methods.add(extra)
                return dict(status='review_required')
            output=self.root/'changed-set'
            with patch('bsa.hvac_project.hvac_package.run',side_effect=package):
                with self.assertRaisesRegex(ValueError,'inventory changed during'):run(self.configuration,output,font='host font')
            self.assertFalse((output/'project-run.json').exists())

    def test_runtime_fields_escape_invalid_selector_and_overwrite_reject(self):
        original = self.create()
        for changed in (dict(original, autocad='from untrusted data'), dict(original, command='anything')):
            self.configuration.write_text(json.dumps(changed))
            with self.assertRaisesRegex(ValueError, 'no engine or command'): load(self.configuration)
        changed = json.loads(json.dumps(original)); changed['files']['plan'] = str(self.plan)
        self.configuration.write_text(json.dumps(changed))
        with self.assertRaisesRegex(ValueError, 'relative'): load(self.configuration)
        changed = json.loads(json.dumps(original)); changed['files']['plan'] = '../../../outside.json'
        self.configuration.write_text(json.dumps(changed))
        with self.assertRaisesRegex(ValueError, 'Repository-local'): load(self.configuration)
        with self.assertRaisesRegex(ValueError, 'declared native'):
            create(self.plan, self.root/'invalid.json', system_paths_native_task='engineering')
        self.assertFalse((self.root/'invalid.json').exists())
        self.configuration.write_text(json.dumps(original))
        with self.assertRaisesRegex(ValueError, 'separate'):
            run(self.configuration, self.root, font='host font')

    def test_configuration_change_during_final_inventory_cannot_issue_receipt(self):
        from bsa import hvac_project

        output = self.root / 'late-change'
        with patch.object(hvac_project, 'method_inputs', return_value={ROOT/'src/bsa/_air/hvac_project.py'}):
            self.create()
            inventory = hvac_project.inventory

            def after_inputs(*args):
                pins = inventory(*args)
                if output.exists():
                    self.configuration.write_bytes(self.configuration.read_bytes() + b' ')
                return pins

            def package(plan, out, **options):
                out.mkdir()
                (out/'package.json').write_text('{}')
                return dict(status='review_required')

            with patch.object(hvac_project, 'inventory', side_effect=after_inputs), \
                    patch('bsa.hvac_project.hvac_package.run', side_effect=package):
                with self.assertRaisesRegex(ValueError, 'configuration changed during final inventory'):
                    run(self.configuration, output, font='host font')
        self.assertTrue((output/'package.json').is_file())
        self.assertFalse((output/'project-run.json').exists())

    def test_mutation_during_execution_keeps_completion_receipt_absent(self):
        self.create()
        for target in (self.configuration, self.plan.parent/'source.dxf'):
            raw = target.read_bytes(); output = self.root/('mutate-'+target.suffix[1:])
            def package(plan, out, **kwargs):
                out.mkdir(); (out/'package.json').write_text('{}')
                target.write_bytes(raw+b' ')
                return dict(status='review_required')
            with patch('bsa.hvac_project.hvac_package.run', side_effect=package):
                with self.assertRaisesRegex(ValueError, 'changed during'):
                    run(self.configuration, output, font='host font')
            self.assertFalse((output/'project-run.json').exists())
            target.write_bytes(raw)

    def test_adpi_document_pin_and_source_replacement_reject(self):
        source = self.root/'criterion.txt'; source.write_text('Synthetic source pin control only')
        settings = self.root/'adpi.json'
        settings.write_text(json.dumps(dict(source=source.name, source_sha256=digest(source),
            criterion=dict(source='Synthetic source pin control',room_load_range_W_m2=[35,160],ratio_range=[1,3.4]),
            room_load_W_m2=None,facts={k:None for k in ('room_load_verified','product_category_verified','lengths_verified','installation_verified','edition_selected')})))
        create(self.plan, self.configuration, adpi_settings=settings)
        self.assertIn(source, load(self.configuration)[2])
        source.write_text('Changed source')
        with self.assertRaisesRegex(ValueError, 'source changed'): load(self.configuration)
        with self.assertRaisesRegex(ValueError, 'ADPI source hash'):
            create(self.plan, self.root/'bad-adpi.json', adpi_settings=settings)

    def test_adpi_fact_evidence_enters_complete_project_inventory(self):
        source=self.root/'criterion.txt';source.write_text('Synthetic criterion')
        extra=self.root/'category.txt';extra.write_text('Synthetic category evidence')
        settings=self.root/'settings.json'
        settings.write_text(json.dumps(dict(source=source.name,source_sha256=digest(source),criterion={},facts={},room_load_W_m2=None,
            fact_evidence=dict(product_category_verified=[dict(source=extra.name,sha256=digest(extra),locator='Synthetic paragraph',note='Source inventory control only')]))))
        create(self.plan,self.configuration,adpi_settings=settings)
        self.assertIn(extra,load(self.configuration)[2])
        extra.write_text('Changed evidence')
        with patch('bsa.hvac_project.hvac_package.run') as package:
            with self.assertRaisesRegex(ValueError,'source changed'):
                run(self.configuration,self.root/'changed',font='host font')
            package.assert_not_called()

    def test_terminal_performance_inventory_and_omitted_source_reject(self):
        source=self.root/'manufacturer.txt';source.write_text('Synthetic performance source')
        catalogue=self.root/'performance.json';catalogue.write_text('{}')
        settings=self.root/'performance-settings.json'
        settings.write_text(json.dumps(dict(source=source.name,source_sha256=digest(source),catalogue=catalogue.name,
            catalogue_sha256=digest(catalogue),conditions='Synthetic source inventory only')))
        original=create(self.plan,self.configuration,terminal_performance=settings)
        files,_,pins=load(self.configuration)
        self.assertEqual(files['terminal_performance'],settings)
        self.assertIn(source,pins);self.assertIn(catalogue,pins)
        key=next(p for p in original['input_hashes'] if p.endswith('manufacturer.txt'))
        original['input_hashes'].pop(key);self.configuration.write_text(json.dumps(original))
        with self.assertRaisesRegex(ValueError,'Complete current'):load(self.configuration)
        source.write_text('Changed manufacturer source')
        with self.assertRaisesRegex(ValueError,'source hash'):
            create(self.plan,self.root/'changed.json',terminal_performance=settings)
