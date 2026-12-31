import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from bsa.cli import digest
from bsa.delivery import template,assess,run,pointer
from bsa.engine import ProjectError
from bsa.workflow import execute,verify

ROOT=Path(__file__).resolve().parents[1]


class DeliveryReviewTests(unittest.TestCase):
    def test_reading_workflow_evidence_does_not_load_delivery_or_execution(self):
        probe = """
import sys
sys.path.insert(0, "src")
from bsa import workflow_context, workflow_status
assert workflow_status.context is workflow_context.context
forbidden = {"bsa.delivery", "bsa.workflow", "bsa.workflow_execution", "bsa.workflow_cli"}
assert forbidden.isdisjoint(sys.modules), forbidden.intersection(sys.modules)
"""
        subprocess.run([sys.executable, "-I", "-B", "-c", probe], check=True, cwd=ROOT)
        from bsa import air_design_review, delivery, project_inputs
        from bsa.changes.core import methods

        self.assertIs(air_design_review.pointer, delivery.pointer)
        self.assertIs(delivery.relative_file, project_inputs.relative_file)
        self.assertTrue({
            "src/bsa/_workflow/change_access.py", "src/bsa/_workflow/workflow_context.py",
            "src/bsa/_platform/project_inputs.py",
        } <= methods().keys())

    def test_remaining_review_agenda_preserves_manual_execution_and_source(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'runs') as folder:
            plan,root,path,review=self.fixture(Path(folder));self.fill(root,review)
            review['requirements'][0]['status']='pending'
            path.write_text(json.dumps(review));before=digest(root/'workflow.json')
            result=run(plan,root,path,Path(folder)/'agenda')
            agenda=result['review_agenda']
            self.assertEqual(agenda['scoped_reviewed_requirement_ids'],['R1'])
            self.assertEqual(agenda['remaining_requirement_count'],1)
            self.assertEqual([g['task'] for g in agenda['remaining_tasks']],['electrical'])
            self.assertEqual(agenda['remaining_tasks'][0]['requirements'][0]['quote'],result['requirements'][0]['quote'])
            self.assertEqual(result['requirements'][1]['execution_status'],'pending')
            self.assertTrue(agenda['execution_gates_unchanged'])
            self.assertEqual(before,digest(root/'workflow.json'))
            self.assertIn('Remaining requirement reviews',(Path(folder)/'agenda/report.html').read_text())
            self.assertFalse(result['design_accepted'])

    def test_invalid_review_has_no_remaining_agenda(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'runs') as folder:
            plan,root,path,review=self.fixture(Path(folder));self.fill(root,review)
            review['plan_sha256']='0'*64;path.write_text(json.dumps(review))
            result=assess(plan,root,path)
            self.assertEqual(result['status'],'failed')
            self.assertIsNone(result['review_agenda'])

    def test_manual_scoped_pass_does_not_unblock_dependent_review(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'runs') as folder:
            outer=Path(folder);plan,root,path,review=self.fixture(outer)
            data=json.loads(plan.read_text())
            data['tasks'].append(dict(id='downstream',kind='manual',description='Requires original manual execution gate',requires_pass=['review']))
            data['requirements'].append(dict(data['requirements'][1],id='R2',task='downstream'))
            plan.write_text(json.dumps(data));root=outer/'dependent-run';execute(plan,root)
            path=outer/'dependent-review.json';review=template(plan,root,path);self.fill(root,review);path.write_text(json.dumps(review))
            result=assess(plan,root,path);agenda=result['review_agenda']
            self.assertEqual(agenda['scoped_reviewed_requirement_ids'],['R0','R1'])
            group=agenda['remaining_tasks'][0]
            self.assertEqual(group['task'],'downstream')
            self.assertEqual(group['blocked_by'],['review'])
            self.assertEqual(group['requirements'][0]['effective_review_status'],'pending')

    def test_multiple_remaining_requirements_share_one_task_without_losing_quotes(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'runs') as folder:
            outer=Path(folder);plan,root,path,review=self.fixture(outer)
            data=json.loads(plan.read_text())
            data['requirements'].append(dict(data['requirements'][0],id='R2',acceptance='Separate full source obligation'))
            plan.write_text(json.dumps(data));root=outer/'grouped-run';execute(plan,root)
            path=outer/'grouped-review.json';template(plan,root,path)
            result=assess(plan,root,path);agenda=result['review_agenda']
            self.assertEqual(agenda['remaining_requirement_count'],3)
            self.assertEqual(len(agenda['remaining_tasks']),2)
            group=agenda['remaining_tasks'][0]
            self.assertEqual([row['id'] for row in group['requirements']],['R0','R2'])
            self.assertEqual(group['requirements'][1]['acceptance'],'Separate full source obligation')

    def test_pending_automated_execution_stays_in_review_agenda(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'runs') as folder:
            plan,root,path,review=self.fixture(Path(folder),native=True);self.fill(root,review)
            path.write_text(json.dumps(review));result=assess(plan,root,path)
            agenda=result['review_agenda']
            self.assertEqual(agenda['scoped_reviewed_requirement_ids'],['R0'])
            self.assertEqual(agenda['remaining_tasks'][0]['requirements'][0]['recorded_review_status'],'pass')
            self.assertEqual(agenda['remaining_tasks'][0]['requirements'][0]['effective_review_status'],'pending')
            self.assertEqual(agenda['remaining_tasks'][0]['execution_status'],'pending')

    def test_readable_review_keeps_effective_counts_source_and_escaped_observations(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'runs') as folder:
            plan,root,path,review=self.fixture(Path(folder));self.fill(root,review)
            review['requirements'][1]['status']='pending'
            review['requirements'][0]['notes']='Scoped observation <script>untrusted()</script> & source text'
            path.write_text(json.dumps(review))
            out=Path(folder)/'readable-audit';result=run(plan,root,path,out)
            self.assertEqual([r['effective_review_status'] for r in result['requirements']],['pass','pending'])
            text=(out/'report.html').read_text()
            self.assertIn('pass: <strong>1</strong>',text)
            self.assertIn('pending: <strong>1</strong>',text)
            self.assertIn('&lt;script&gt;untrusted()&lt;/script&gt; &amp; source text',text)
            self.assertNotIn('<script>',text)
            self.assertEqual(text.count('<article>'),2)
            self.assertIn(result['requirements'][0]['quote'],text)
            self.assertIn('Recorded review',text);self.assertIn('Effective review',text)
            self.assertIn('Source locator',text);self.assertIn('Input blockers',text)
            self.assertFalse(result['design_accepted'])

    def test_retained_engineering_requests_survive_scoped_review_and_escape_html(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'runs') as folder:
            plan,root,path,review=self.fixture(Path(folder));self.fill(root,review);path.write_text(json.dumps(review))
            from bsa.workflow_status import diagnose
            diagnosis=diagnose(plan,root)
            request=dict(terminal='T<1>',condition='maximum',code='applicability_review',requested='<script>untrusted()</script> & source',evidence=dict(classification='assumed'))
            diagnosis['tasks'][0]['module_state']=dict(engineering_review_requests=[request])
            diagnosis['engineering_actions']=[dict(task='electrical',status='pending',requirement_ids=['R0'],data_requests=[request],evidence='electrical/calculations.json',evidence_sha256=digest(root/'electrical/calculations.json'))]
            with patch('bsa.workflow_status.task_summary',return_value=diagnosis):
                out=Path(folder)/'engineering-audit';result=run(plan,root,path,out)
            self.assertTrue(result['review_checks_pass']);self.assertFalse(result['design_accepted'])
            self.assertEqual(result['requirements'][0]['engineering_review_requests'],[request])
            self.assertEqual(result['requirements'][1]['engineering_review_requests'],[])
            text=(out/'report.html').read_text()
            self.assertIn('1 retained requests',text);self.assertIn('Requirements: R0',text)
            self.assertIn('T&lt;1&gt; / maximum: applicability review',text)
            self.assertIn('electrical/calculations.json',text)
            self.assertIn('&lt;script&gt;untrusted()&lt;/script&gt; &amp; source',text);self.assertNotIn('<script>',text)

    def test_manual_review_cannot_clear_its_required_pending_parent(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'runs') as folder:
            outer=Path(folder);plan,root,path,review=self.fixture(outer)
            data=json.loads(plan.read_text())
            data['tasks'][0]={'id':'electrical','kind':'manual','description':'Required upstream inspection'}
            data['tasks'][1]['requires_pass']=['electrical']
            plan.write_text(json.dumps(data))
            run_root=outer/'gated';execute(plan,run_root)
            review_path=outer/'gated-review.json';record=template(plan,run_root,review_path)
            # Manual inspection has no generated artifact; reuse a recorded HTML
            # artifact only to exercise reviewer assertions, not engineering proof.
            for row in record['requirements']:
                row.update(status='pass',reviewer='Test assertion',reviewed_at_utc='2026-11-09T00:00:00Z',
                           notes='Synthetic review assertion',evidence=[dict(artifact='index.html',sha256=digest(run_root/'index.html'))])
            review_path.write_text(json.dumps(record))
            result=assess(plan,run_root,review_path)
            self.assertEqual(result['requirements'][0]['effective_review_status'],'pass')
            self.assertEqual(result['requirements'][1]['effective_review_status'],'pending')
            self.assertEqual(result['requirements'][1]['blocked_by'],['electrical'])
            self.assertFalse(result['review_checks_pass'])

    def test_forged_passing_child_is_rejected_by_delivery_audit(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'runs') as folder:
            outer=Path(folder);plan=ROOT/'examples/shared-lighting-plan.json'
            root=outer/'run';execute(plan,root)
            report_path=root/'workflow.json';report=json.loads(report_path.read_text())
            report['tasks']['native']['status']='pass'
            for r in report['requirements']:
                if r['task']=='native':r['execution_status']='pass'
            report_path.write_text(json.dumps(report))
            path=outer/'review.json';template(plan,root,path)
            result=assess(plan,root,path)
            self.assertEqual(result['status'],'failed')
            self.assertTrue(any('nonpassing dependencies' in x for x in result['issues']))

    def test_versioned_example_keeps_missing_engineering_evidence_pending(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'runs') as folder:
            root=Path(folder);plan=ROOT/'examples/delivery-plan.json';execute(plan,root/'run')
            review_path=root/'review.json';template(plan,root/'run',review_path)
            result=assess(plan,root/'run',review_path)
            self.assertEqual(result['status'],'needs_review');self.assertEqual(len(result['requirements']),3)
            self.assertEqual(result['requirements'][2]['execution_status'],'pending')
            self.assertFalse(result['design_accepted'])

    def fixture(self,root,native=False):
        shutil.copyfile(ROOT/'examples/office-electrical/project.json',root/'project.json')
        brief=root/'brief.md';quote='Produce the conditional electrical results and review the delivered evidence.'
        brief.write_text(quote+'\n')
        tasks=[dict(id='electrical',kind='electrical',project='project.json'),
               dict(id='review',kind='native_cad',depends_on='electrical') if native else dict(id='review',kind='manual',description='Review actual evidence; not full engineering certification')]
        plan=dict(version=1,brief='brief.md',brief_sha256=digest(brief),passage_dispositions={'P001':'requirement'},tasks=tasks,
                  requirements=[dict(id='R'+str(i),passage='P001',quote=quote,task=t['id'],acceptance='Conditional result and cited evidence review; engineering acceptance separate') for i,t in enumerate(tasks)])
        path=root/'plan.json';path.write_text(json.dumps(plan));execute(path,root/'run')
        review_path=root/'review.json';review=template(path,root/'run',review_path)
        return path,root/'run',review_path,review

    def fill(self,root,review):
        artifact='electrical/calculations.json'
        for row in review['requirements']:
            row.update(status='pass',reviewer='Automated test fixture assertion',reviewed_at_utc='2026-11-08T00:00:00Z',
                       notes='Fixture exercises recorded review consistency; it does not certify an engineering design.',
                       evidence=[dict(artifact=artifact,sha256=digest(root/artifact))],
                       checks=[dict(artifact=artifact,pointer='/calculated_checks_pass',expected=True,basis='Conditional adapter checks requested by source requirement')])

    def test_review_uses_one_context_and_rechecks_evidence_after_diagnosis(self):
        from unittest.mock import patch
        from bsa import delivery, workflow_context, workflow_status

        self.assertIs(delivery.context, workflow_context.context)
        self.assertIs(workflow_status.context, workflow_context.context)
        with tempfile.TemporaryDirectory(dir=ROOT/'runs') as folder:
            plan, root, path, review = self.fixture(Path(folder))
            self.fill(root, review)
            path.write_text(json.dumps(review))
            summarize = workflow_status.task_summary

            def altered(*args):
                summary = summarize(*args)
                (root / "electrical/calculations.json").write_text("{}")
                return summary

            with (patch.object(workflow_status, "context", side_effect=AssertionError("reloaded review")),
                  patch.object(delivery, "context", wraps=workflow_context.context) as read,
                  patch.object(delivery, "verify", wraps=verify) as final_check,
                  patch.object(workflow_status, "task_summary", side_effect=altered)):
                result = assess(plan, root, path)
            read.assert_called_once_with(plan, root)
            final_check.assert_called_once_with(root)
            self.assertFalse(result["source_integrity_pass"])
            self.assertFalse(result["review_checks_pass"])
            self.assertEqual(result["status"], "failed")

    def test_template_pending_and_complete_scoped_assertions_never_certify_design(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'runs') as folder:
            plan,root,path,review=self.fixture(Path(folder))
            result=assess(plan,root,path);self.assertEqual(result['status'],'needs_review')
            self.assertTrue(all(r['effective_review_status']=='pending' for r in result['requirements']))
            before=digest(root/'workflow.json');self.fill(root,review);path.write_text(json.dumps(review))
            result=run(plan,root,path,Path(folder)/'audit')
            self.assertTrue(result['review_checks_pass']);self.assertEqual(result['status'],'review_complete')
            self.assertFalse(result['design_accepted']);self.assertEqual(digest(root/'workflow.json'),before)
            self.assertTrue(verify(root)['integrity_pass'])

    def test_failed_boolean_fact_overrides_recorded_pass(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'runs') as folder:
            plan,root,path,review=self.fixture(Path(folder));self.fill(root,review)
            review['requirements'][0]['checks'][0]['pointer']='/design_accepted';path.write_text(json.dumps(review))
            result=assess(plan,root,path)
            self.assertEqual(result['status'],'failed');self.assertFalse(result['review_checks_pass'])
            self.assertFalse(result['requirements'][0]['facts'][0]['actual'])

    def test_missing_review_source_text_change_and_edited_run_matrix_fail(self):
        for action in ('missing','source','matrix','fingerprint','duplicate','locator'):
            with self.subTest(action=action),tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'runs') as folder:
                plan,root,path,review=self.fixture(Path(folder));self.fill(root,review)
                if action=='missing':review['requirements'].pop()
                elif action=='fingerprint':review['requirements'][0]['requirement_sha256']='0'*64
                elif action=='duplicate':review['requirements'][1]['id']=review['requirements'][0]['id']
                elif action=='source':
                    p=json.loads(plan.read_text());p['requirements'][0]['acceptance']='An easier, different condition';plan.write_text(json.dumps(p))
                elif action=='locator':
                    p=json.loads((root/'workflow.json').read_text());p['requirements'][0]['source_locator']={'invented_page':999};(root/'workflow.json').write_text(json.dumps(p))
                else:
                    p=json.loads((root/'workflow.json').read_text());p['requirements'][0]['acceptance']='Unrecorded narrower review';(root/'workflow.json').write_text(json.dumps(p))
                path.write_text(json.dumps(review));result=assess(plan,root,path)
                self.assertEqual(result['status'],'failed');self.assertFalse(result['review_checks_pass'])

    def test_artifact_and_attachment_changes_are_not_hidden(self):
        for action in ('artifact','attachment','escape'):
            with self.subTest(action=action),tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'runs') as folder:
                plan,root,path,review=self.fixture(Path(folder));self.fill(root,review)
                image=root/'supplemental.txt';image.write_text('Synthetic supplemental test evidence, not an actual rendered drawing')
                attachment=dict(path=image.name,sha256=digest(image),source_artifact='electrical/calculations.json',source_sha256=digest(root/'electrical/calculations.json'))
                review['requirements'][0]['attachments']=[attachment]
                if action=='artifact':
                    artifact=root/'electrical/calculations.json';artifact.write_bytes(artifact.read_bytes()+b'\n')
                elif action=='attachment':image.write_text('changed')
                else:attachment['path']='../review.json'
                path.write_text(json.dumps(review));result=assess(plan,root,path)
                self.assertEqual(result['status'],'failed');self.assertFalse(result['review_checks_pass'])

    def test_missing_engine_cannot_be_cleared_by_review_assertion(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'runs') as folder:
            plan,root,path,review=self.fixture(Path(folder),native=True);self.fill(root,review);path.write_text(json.dumps(review))
            result=assess(plan,root,path)
            self.assertEqual(result['status'],'needs_review')
            self.assertEqual(result['requirements'][1]['effective_review_status'],'pending')

    def test_failed_task_cannot_be_cleared_and_outputs_do_not_overwrite_inputs(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'runs') as folder:
            outer=Path(folder);plan,root,path,review=self.fixture(outer)
            with self.assertRaises(ProjectError):template(plan,root,root/'review.json')
            with self.assertRaises(ProjectError):run(plan,root,path,root/'audit')
            data=json.loads((outer/'project.json').read_text());data['circuits'][0]['breaker_a']=.1;(outer/'project.json').write_text(json.dumps(data))
            execute(plan,outer/'failed');failed=outer/'failed-review.json';review=template(plan,outer/'failed',failed)
            self.fill(outer/'failed',review)
            for row in review['requirements']:row['checks']=[]
            failed.write_text(json.dumps(review));result=assess(plan,outer/'failed',failed)
            self.assertEqual(result['requirements'][0]['effective_review_status'],'fail')

    def test_json_pointer_array_and_escape_rules(self):
        self.assertTrue(pointer({'a/b':[{'~field':True}]},'/a~1b/0/~0field'))
        for path in ('/a/-1','/a/01','/a/~2'):
            with self.assertRaises(ProjectError):pointer({'a':[True]},path)


if __name__=='__main__':unittest.main()
