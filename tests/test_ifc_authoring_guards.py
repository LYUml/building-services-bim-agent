"""A verified model can only be inherited while its whole evidence set is immutable."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bsa import bim, ifc_model_evidence, module_runtime, workflow, workflow_modules
from bsa.module_runtime import VerifiedResult
from bsa.modules import run
from bsa.source_refs import file_hash
from bsa.workflow_execution import guards, runner

ROOT = Path(__file__).resolve().parents[1]


class AuthoringGuardTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT / 'runs')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in ('modular-bound-analysis-plan.json', 'modular/bound-air-authoring.json',
                     'modular/bound-air-budget.json', 'modular/bound-air-brief.md',
                     'rectangular-air/straight-wall.json', 'rectangular-air/binding-project.json',
                     'rectangular-air/binding.json'):
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((ROOT / 'examples' / name).read_bytes())
        self.plan = self.root / 'modular-bound-analysis-plan.json'
        self.request = self.root / 'modular/bound-air-authoring.json'
        self.provider = ifc_model_evidence.DESCRIPTION['id']

    def test_checked_result_revalidates_every_identity_and_never_shares_mutable_data(self):
        folder = self.root / 'model'
        path = folder / 'result.json'
        model = folder / 'native/model.ifc'
        method = self.root / 'local-method.py'
        method.write_text('# Local test method')
        original = module_runtime.method_paths
        with patch.object(module_runtime, 'method_paths', lambda p: [*original(p), method]), \
                patch.object(bim, 'inspect_saved', wraps=bim.inspect_saved) as reopen:
            result = run(self.request, self.provider, folder)
            first = VerifiedResult(path, ifc_model_evidence)
            first.check(path)['payload']['checks'].clear()
            self.assertEqual(first.check(path), result)
            for item in (path, self.request, self.root / 'rectangular-air/straight-wall.json', method, model):
                with self.subTest(changed=item.name):
                    data = item.read_bytes()
                    item.write_bytes(data + b' ')
                    with self.assertRaises(ValueError):
                        first.check(path)
                    item.write_bytes(data)
            extra = folder / 'native/extra.txt'
            extra.write_text('unregistered')
            with self.assertRaisesRegex(ValueError, 'inventory'):
                first.check(path)
            extra.rename(self.root / 'extra.txt')
            moved = self.root / 'held.ifc'
            model.rename(moved)
            with self.assertRaises(ValueError):
                first.check(path)
            model.write_bytes(moved.read_bytes())
            with self.assertRaisesRegex(ValueError, 'identity'):
                first.check(path)
            moved.replace(model)
            alias = self.root / 'other.json'
            alias.write_bytes(path.read_bytes())
            with self.assertRaisesRegex(ValueError, 'path'):
                first.check(alias)
            with patch.dict(os.environ, BSA_PROJECT_ROOT=str(folder)), self.assertRaisesRegex(ValueError, 'workspace'):
                first.check(path)
            self.assertEqual(first.check(path), result)
            self.assertEqual(reopen.call_count, 1)
            self.assertEqual(VerifiedResult(path, ifc_model_evidence).check(path), result)
            self.assertEqual(reopen.call_count, 2)

    def test_unavailable_and_fully_rehashed_false_evidence_cannot_seed_a_snapshot(self):
        folder = self.root / 'disabled'
        run(self.request, self.provider, folder, disabled=True)
        with self.assertRaisesRegex(ValueError, 'completed'):
            VerifiedResult(folder / 'result.json', ifc_model_evidence)
        folder = self.root / 'model'
        result = run(self.request, self.provider, folder)
        report = folder / 'native/bim-verification.json'
        data = json.loads(report.read_bytes())
        data['devices'] = []
        report.write_text(json.dumps(data))
        result['artifacts']['native/bim-verification.json'] = result['payload']['verification']['sha256'] = file_hash(report)
        path = folder / 'result.json'
        path.write_text(json.dumps(result))
        with self.assertRaisesRegex(ValueError, 'IFC replay'):
            VerifiedResult(path, ifc_model_evidence)

    def test_intermediate_guards_check_files_and_final_guard_reopens_model(self):
        counts = []
        inherited = []
        materialize = workflow_modules.materialize

        def inherit(*args, **kwargs):
            before = reopen.call_count
            request = materialize(*args, **kwargs)
            inherited.append(reopen.call_count - before)
            return request


        def check(ctx, *, final=False):
            before = reopen.call_count
            guards.verify_outputs(ctx, final=final)
            if 'model' in ctx.tasks:
                counts.append((final, reopen.call_count - before))

        with patch.object(bim, 'inspect_saved', wraps=bim.inspect_saved) as reopen, \
                patch.object(workflow_modules, 'materialize', side_effect=inherit), \
                patch.object(runner, 'verify_outputs', side_effect=check):
            result = workflow.execute(self.plan, self.root / 'run')
            self.assertEqual(result['tasks']['budget']['status'], 'pass')
            self.assertEqual(inherited, [0])
            self.assertEqual(counts, [(False, 0), (False, 0), (True, 1)])
            before = reopen.call_count
            self.assertTrue(workflow.verify(self.root / 'run')['integrity_pass'])
            self.assertGreater(reopen.call_count, before)

    def test_consumer_is_blocked_if_a_model_is_replaced_after_its_own_verification(self):
        def check(ctx, *, final=False):
            if set(ctx.tasks) != {'model'} or final:
                return guards.verify_outputs(ctx, final=final)
            model = ctx.out / 'model/native/model.ifc'
            original = self.root / 'held.ifc'
            model.rename(original)
            try:
                model.write_bytes(original.read_bytes())
                guards.verify_outputs(ctx)
            finally:
                original.replace(model)

        with patch.object(runner, 'verify_outputs', side_effect=check), \
                patch('bsa.providers.rectangular_ifc_air.execute') as consumer:
            result = workflow.execute(self.plan, self.root / 'run')
            self.assertEqual(result['tasks']['budget']['status'], 'fail')
            self.assertIn('file identity changed', result['tasks']['budget']['scope'])
            self.assertEqual(result['tasks']['review']['status'], 'pending')
            consumer.assert_not_called()
