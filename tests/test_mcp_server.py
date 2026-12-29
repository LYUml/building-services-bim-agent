import asyncio
import base64
import hashlib
import contextlib
import copy
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import subprocess
import tempfile
import unittest

if importlib.util.find_spec('mcp'):
    from mcp import ClientSession,StdioServerParameters
    from mcp.client.stdio import stdio_client

ROOT=Path(__file__).resolve().parents[1]


@unittest.skipUnless(importlib.util.find_spec('mcp'),'requires optional pinned MCP SDK')
class MCPServerTests(unittest.IsolatedAsyncioTestCase):
    async def test_fds_probe_requires_host_release_and_rejects_runtime_override(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'runs') as folder:
            root=Path(folder)
            params=StdioServerParameters(command=sys.executable,args=['-m','bsa.mcp_server'],
                cwd=str(ROOT),env={**os.environ,'BSA_PROJECT_ROOT':str(root)})
            async with stdio_client(params) as streams:
                async with ClientSession(*streams) as session:
                    await session.initialize()
                    args=dict(source='case.fds',out='case-output')
                    tool='bsa_run_fds_temperature_probe'
                    missing=await session.call_tool(tool,args)
                    self.assertTrue(missing.isError)
                    self.assertIn('host FDS release',missing.content[0].text)
                    override=await session.call_tool(tool,{**args,'release':'arbitrary.exe'})
                    self.assertTrue(override.isError)
                    self.assertFalse((root/'case-output').exists())

    async def test_revit_pipe_preparation_cli_and_stdio(self):
        from bsa.source_refs import file_hash
        with tempfile.TemporaryDirectory(dir=ROOT/'runs') as folder:
            parent=Path(folder)
            root=parent/'project'
            root.mkdir()
            source=root/'brief.txt'
            source.write_text('Synthetic pipe design basis',encoding='utf-8')
            model=root/'fixture.rvt'
            model.write_bytes(b'Synthetic RVT identity only')
            inventory=dict(document_path=str(model),saved_rvt_sha256=file_hash(model),units='metres',
                           pipe_types=[dict(unique_id='p')],system_types=[dict(unique_id='s')],
                           levels=[dict(unique_id='l')])
            (root/'inventory.json').write_text(json.dumps(inventory),encoding='utf-8')
            basis=dict(source=dict(path=source.name,sha256=file_hash(source),locator='Line 1'),
                       pipe=dict(PipeTypeUniqueId='p',SystemTypeUniqueId='s',LevelUniqueId='l',
                                 StartMetres=[0,0,0],EndMetres=[2,0,0],DiameterMetres=0.05))
            (root/'basis.json').write_text(json.dumps(basis),encoding='utf-8')
            env={**os.environ,'BSA_PROJECT_ROOT':str(root)}
            cmd=[sys.executable,'-m','bsa.cli','revit-prepare-pipe','--inventory','inventory.json',
                 '--model',model.name,'--basis','basis.json','--out','cli']
            cli=subprocess.run(cmd,cwd=root,env=env,capture_output=True,text=True,check=False)
            self.assertEqual(cli.returncode,0,cli.stderr)
            params=StdioServerParameters(command=sys.executable,args=['-m','bsa.mcp_server'],cwd=str(ROOT),env=env)
            async with stdio_client(params) as streams:
                async with ClientSession(*streams) as session:
                    await session.initialize()
                    args=dict(inventory='inventory.json',model=model.name,basis='basis.json',out='mcp')
                    tool='bsa_prepare_revit_pipe'
                    result=await session.call_tool(tool,args)
                    self.assertFalse(result.isError,str(result.content))
                    self.assertFalse(result.structuredContent['native_executed'])
                    self.assertEqual(result.structuredContent,json.loads(cli.stdout))
                    self.assertEqual((root/'cli/pipe-request.json').read_bytes(),
                                     (root/'mcp/pipe-request.json').read_bytes())
                    outside=parent/'outside.txt'
                    outside.write_bytes(source.read_bytes())
                    basis['source']['path']='../outside.txt'
                    (root/'basis.json').write_text(json.dumps(basis),encoding='utf-8')
                    rejected=await session.call_tool(tool,{**args,'out':'escaped'})
                    self.assertTrue(rejected.isError)
                    self.assertFalse((root/'escaped').exists())

    async def test_revit_inventory_cli_and_stdio(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            model=root/'synthetic.rvt'
            model.write_bytes(b'Synthetic RVT identity only')
            inventory=dict(document_path=str(model),saved_rvt_sha256=hashlib.sha256(model.read_bytes()).hexdigest(),
                units='metres',pipes=[],fittings=[])
            for kind,owner,peer,x in (('pipes','pipe','elbow',0),('fittings','elbow','pipe',0.02)):
                reference=dict(owner_unique_id=peer,connector_id=1,domain='DomainPiping',
                    connector_type='End',origin_m=[0.02-x,0,0],api_connected_to=True,
                    reciprocal_reference=True,separation_m=0.02)
                inventory[kind].append(dict(unique_id=owner,connectors=[dict(id=1,
                    domain='DomainPiping',connector_type='End',origin_m=[x,0,0],
                    physically_connected=True,references=[reference])]))
            (root/'inventory.json').write_text(json.dumps(inventory),encoding='utf-8')
            basis=root/'expected.json'
            basis.write_text(json.dumps(dict(source='Synthetic schedule row 1',
                required_pairs=[[['pipe',1],['elbow',1]]],
                port_positions_m=[dict(port=['elbow',1],origin_m=[0,0,0])])),encoding='utf-8')
            env={**os.environ,'BSA_PROJECT_ROOT':str(root)}
            cmd=[sys.executable,'-m','bsa.cli','revit-inventory-check','--inventory',str(root/'inventory.json'),
                '--model',str(model),'--out',str(root/'cli.json'),'--tolerance-m','0.001',
                '--expected-connections',str(basis)]
            cli=subprocess.run(cmd,cwd=ROOT,env=env,capture_output=True,text=True,check=False)
            self.assertEqual(cli.returncode,2,cli.stderr)
            expected=json.loads(cli.stdout)
            self.assertEqual(expected['diagnostic_status'],'fail')
            self.assertTrue(all('endpoint_separation' in row['reasons'] for row in expected['issues']))
            self.assertFalse(expected['design_accepted'])
            self.assertEqual(expected['expected_connections']['unconfirmed_pairs'],[[['elbow',1],['pipe',1]]])
            self.assertAlmostEqual(expected['expected_connections']['port_position_checks'][0]['displacement_m'],0.02)
            self.assertEqual(expected['expected_connections_sha256'],hashlib.sha256(basis.read_bytes()).hexdigest())
            other_model = root / 'other.rvt'
            other_model.write_bytes(model.read_bytes())
            wrong_model_cmd = cmd.copy()
            wrong_model_cmd[cmd.index('--model') + 1] = str(other_model)
            wrong_model_cmd[cmd.index('--out') + 1] = str(root / 'wrong-cli.json')
            wrong_model = subprocess.run(wrong_model_cmd, cwd=ROOT, env=env, capture_output=True, text=True)
            self.assertEqual(wrong_model.returncode, 2)
            self.assertIn('does not match the selected saved model', wrong_model.stderr)
            self.assertFalse((root / 'wrong-cli.json').exists())
            params=StdioServerParameters(command=sys.executable,args=['-m','bsa.mcp_server'],cwd=str(ROOT),env=env)
            async with stdio_client(params) as streams:
                async with ClientSession(*streams) as session:
                    await session.initialize()
                    args=dict(inventory='inventory.json',model=model.name,out='mcp.json',tolerance_m=0.001,
                              expected_connections=basis.name)
                    tool='bsa_check_revit_inventory'
                    result=await session.call_tool(tool,args)
                    self.assertFalse(result.isError,str(result.content))
                    self.assertEqual(result.structuredContent,expected)
                    self.assertEqual((root/'cli.json').read_bytes(),(root/'mcp.json').read_bytes())
                    self.assertTrue((await session.call_tool(tool,args)).isError)
                    bad=await session.call_tool(tool,{**args,'out':'../escape.json'})
                    self.assertTrue(bad.isError)
                    wrong = await session.call_tool(tool, {**args, 'model': other_model.name, 'out': 'wrong-mcp.json'})
                    self.assertTrue(wrong.isError)
                    self.assertIn('does not match the selected saved model', wrong.content[0].text)
                    self.assertFalse((root / 'wrong-mcp.json').exists())
                    model.write_bytes(b'Changed synthetic identity')
                    stale=await session.call_tool(tool,{**args,'out':'stale.json'})
                    self.assertTrue(stale.isError)
                    self.assertIn('does not match',stale.content[0].text)
                    self.assertFalse((root/'stale.json').exists())

    async def test_real_stdio_source_to_engineering_and_workspace_controls(self):
        persistent=os.environ.get('BSA_MCP_TRIAL_OUT')
        if persistent:
            output=Path(persistent).resolve()
            if not output.is_relative_to(ROOT/'runs') or output.exists():raise ValueError('Fresh repository runs trial directory required')
            output.mkdir(parents=True);directory=contextlib.nullcontext(str(output))
        else:directory=tempfile.TemporaryDirectory(dir=ROOT/'runs')
        with directory as folder:
            root=Path(folder);shutil.copyfile(ROOT/'examples/engineering-handoff/brief.md',root/'brief.md')
            shutil.copyfile(ROOT/'docs/evidence/document-intake/source.pdf',root/'source.pdf')
            records=[];rejections=[];references=[]
            renderer=shutil.which('pdftoppm');preview=None;transcription=None
            params=StdioServerParameters(command=sys.executable,args=['-X','utf8','-m','bsa.mcp_server',*(['--pdftoppm',renderer] if renderer else [])],cwd=str(ROOT),env={**os.environ,'BSA_PROJECT_ROOT':str(root),'PYTHONUTF8':'1'})
            with (root/'server.log').open('w',encoding='utf-8') as errors:
                async with stdio_client(params,errlog=errors) as (read,write):
                    async with ClientSession(read,write) as session:
                        initialized=(await session.initialize()).model_dump(mode='json')
                        tools=(await session.list_tools()).tools
                        self.assertIn('bsa_check_revit_inventory', {tool.name for tool in tools})
                        self.assertTrue({'bsa_draw_document','bsa_inspect_drawing_document'} <= {tool.name for tool in tools})
                        for tool in tools:
                            self.assertFalse({'autocad','command','project_root'} & set(tool.inputSchema.get('properties',{})))
                        async def call(name,args):
                            result=await session.call_tool(name,args)
                            self.assertFalse(result.isError,str(result.content))
                            records.append(dict(tool=name,arguments=args,result=result.model_dump(mode='json')))
                            return result.structuredContent
                        graphical=await call('bsa_project_start',dict(brief='source.pdf',out='graphic-intake'))
                        self.assertEqual(graphical['status'],'needs_source_review')
                        before_review=(root/'graphic-intake/intake.json').read_bytes()
                        page=await session.call_tool('bsa_render_source_page',dict(source='source.pdf',page=1,out='source-page'))
                        if renderer:
                            self.assertFalse(page.isError,str(page.content));meta=page.structuredContent
                            image=next(c for c in page.content if c.type=='image')
                            self.assertEqual(hashlib.sha256(base64.b64decode(image.data)).hexdigest(),meta['image_sha256'])
                            self.assertEqual(base64.b64decode(image.data),(root/'source-page/page.png').read_bytes())
                            self.assertFalse(meta['extraction_review_cleared']);self.assertFalse(meta['design_accepted'])
                            self.assertEqual((root/'graphic-intake/intake.json').read_bytes(),before_review)
                            preview=dict(metadata=meta,base64_matches_saved_png=True,extraction_review_unchanged=True)
                            records.append(dict(tool='bsa_render_source_page',arguments=dict(source='source.pdf',page=1,out='source-page'),result=page.model_dump(mode='json')))
                            for bad in [dict(page=2),dict(page=True),dict(page=1,max_side=3000)]:
                                invalid=await session.call_tool('bsa_render_source_page',dict(source='source.pdf',out='invalid-page',**bad))
                                self.assertTrue(invalid.isError);self.assertFalse((root/'invalid-page').exists())
                            pages=[dict(page=1,receipt='source-page/page.json',lines=[dict(text=f'L{i} / LGT-1',box=[[x,660],[x+410,660],[x+410,760],[x,760]]) for i,x in [(1,240),(2,850),(3,1480)]])]
                            prepared=await call('bsa_prepare_visual_transcription',dict(source='source.pdf',pages=pages,sidecar='visual-transcription.json',target='visual-plan.json'))
                            self.assertEqual(prepared['status'],'needs_source_review')
                            visual=await call('bsa_read_source_plan',dict(plan='visual-plan.json'))
                            self.assertEqual([r['text'] for r in visual['documents']['passages']],['L1 / LGT-1','L2 / LGT-1','L3 / LGT-1'])
                            self.assertTrue(all(r['transcription_method']=='host_visual_transcription' and 'confidence' not in r for r in visual['documents']['passages']))
                            blocked_template=await session.call_tool('bsa_handoff_template',dict(plan='visual-plan.json',out='blocked-visual-template.json'))
                            self.assertTrue(blocked_template.isError);self.assertFalse((root/'blocked-visual-template.json').exists())
                            notes={issue['id']:'Actual rendered public page inspected: literal labels checked; no supplied physical dimensions and none inferred. Source graphical completeness and transcription inspected; engineering meaning remains pending.' for issue in visual['documents']['issues']}
                            reviewed=await call('bsa_review_source_plan',dict(plan='visual-plan.json',notes=notes,out='visual-reviewed-plan.json'))
                            self.assertEqual(reviewed['status'],'needs_interpretation')
                            next_plan=await call('bsa_read_source_plan',dict(plan='visual-reviewed-plan.json'))
                            for key in ('tasks','requirements','unresolved_inputs'):self.assertEqual(next_plan['plan'][key],visual['plan'][key])
                            template=await call('bsa_handoff_template',dict(plan='visual-reviewed-plan.json',out='visual-template.json'))
                            self.assertFalse(template['executable']);self.assertEqual(template['original_requirements'],3)
                            transcription=dict(prepared=prepared,reviewed=reviewed,template=template,source_meaning='not_assessed',ordinary_gaps_preserved=True)
                        else:
                            self.assertTrue(page.isError);self.assertFalse((root/'source-page').exists())
                        intake=await call('bsa_project_start',dict(brief='brief.md',out='project'))
                        self.assertEqual(intake['status'],'needs_interpretation')
                        source=await call('bsa_read_source_plan',dict(plan='project/plan.json'))
                        self.assertEqual(len(source['plan']['requirements']),5)
                        await call('bsa_handoff_template',dict(plan='project/plan.json',out='project/template.json'))
                        blank=await session.call_tool('bsa_execute_handoff',dict(plan='project/plan.json',interpretation='project/template.json',target='project/blank-plan.json',out='blank-run'))
                        self.assertTrue(blank.isError);self.assertFalse((root/'blank-run').exists())
                        input_references={'electrical.json':'examples/office-electrical/project.json','air.json':'examples/network-design/project.json',
                            'air-catalogue.json':'examples/network-design/catalogue.json','water.json':'examples/network/water.json','envelopes.json':'examples/mep-ifc/project.json'}
                        for target,name in input_references.items():
                            index=await call('bsa_reference_catalogue',dict(kind='example',query=name))
                            row=next(row for row in index['references'] if row['path']==name)
                            resource=await session.read_resource(row['uri']);data=json.loads(resource.contents[0].text)
                            self.assertEqual(hashlib.sha256(data['content_utf8'].encode('utf-8')).hexdigest(),data['sha256'])
                            self.assertEqual(data['revision'],index['revision']);self.assertFalse(data['design_accepted'])
                            references.append({k:v for k,v in data.items() if k!='content_utf8'})
                            await call('bsa_save_json',dict(path='project/'+target,data=json.loads(data['content_utf8'])))
                        plan=source['plan']
                        tasks=[dict(id='electrical',kind='electrical',project='electrical.json'),dict(id='air',kind='network_design',project='air.json',catalogue='air-catalogue.json'),
                            dict(id='water',kind='network',project='water.json'),dict(id='envelopes',kind='bim',project='envelopes.json'),
                            dict(id='review',kind='manual',requires_pass=['electrical','air','water','envelopes'],description='Review complete original source obligations, physical applicability, products, native drawing and regulatory gaps.')]
                        review=dict(schema='bsa.engineering-handoff/1',source_plan_sha256=source['plan_sha256'],tasks=tasks,
                            requirement_bindings={r['id']:dict(tasks=[t['id']],acceptance=r['quote']) for r,t in zip(plan['requirements'],tasks)},
                            interpretation_notes={i['id']:'Authored public synthetic interpretation; full source quote mapped to existing adapter and declared synthetic references '+json.dumps(references)+'; not semantic generalisation.' for i in plan['unresolved_inputs']},extra_unresolved_inputs=[])
                        await call('bsa_save_json',dict(path='project/interpretation.json',data=review))
                        for path in ['../outside.json','project/interpretation.json','project/program.py']:
                            result=await session.call_tool('bsa_save_json',dict(path=path,data={}))
                            self.assertTrue(result.isError)
                            rejections.append(path)
                        result=await call('bsa_execute_handoff',dict(plan='project/plan.json',interpretation='project/interpretation.json',target='project/engineering-plan.json',out='engineering-run'))
                        self.assertEqual(result['stage_errors'],{});self.assertFalse(result['design_accepted'])
                        checked=await call('bsa_verify_handoff',dict(out='engineering-run'))
                        self.assertTrue(checked['integrity_pass'])
                        self.assertEqual(checked['task_statuses'],dict(electrical='pass',air='pass',water='pass',envelopes='pass',review='pending'))
                        diagnosis=await call('bsa_diagnose_workflow',dict(plan='project/engineering-plan.json',out='engineering-run/workflow'))
                        self.assertFalse(diagnosis['execution_pass'])
                        inventory=await call('bsa_artifact_index',dict(plan='project/engineering-plan.json',out='engineering-run/workflow'))
                        self.assertFalse(inventory['design_accepted'])
                        self.assertEqual(len(inventory['requirements']),5)
                        pending=await call('bsa_delivery_template',dict(plan='project/engineering-plan.json',out='engineering-run/workflow',review='review/pending.json'))
                        self.assertTrue(all(r['status']=='pending' for r in pending['requirements']))
                        assessed=await call('bsa_assess_delivery',dict(plan='project/engineering-plan.json',out='engineering-run/workflow',review='review/pending.json'))
                        self.assertEqual(assessed['status'],'needs_review');self.assertFalse(assessed['review_checks_pass'])
                        self.assertEqual(len(assessed['requirements']),5);self.assertFalse(assessed['design_accepted'])
                        unsupported=copy.deepcopy(pending)
                        unsupported['requirements'][0].update(status='pass',reviewer='Synthetic unsupported assertion',reviewed_at_utc='2026-11-13T00:00:00Z',notes='Control: no artifact evidence supplied')
                        await call('bsa_save_json',dict(path='review/unsupported.json',data=unsupported))
                        rejected=await call('bsa_assess_delivery',dict(plan='project/engineering-plan.json',out='engineering-run/workflow',review='review/unsupported.json'))
                        self.assertEqual(rejected['status'],'failed');self.assertFalse(rejected['review_checks_pass'])
                        self.assertIn('cited original artifacts',' '.join(rejected['issues']))
                        self.assertTrue((await session.call_tool('bsa_delivery_template',dict(plan='project/engineering-plan.json',out='engineering-run/workflow',review='review/pending.json'))).isError)

                        for suffix in ['.json','.ifc']:
                            row=next(r for r in inventory['artifacts'] if r['suffix']==suffix)
                            args=dict(plan='project/engineering-plan.json',out='engineering-run/workflow',artifact=row['path'],workflow_sha256=inventory['workflow_sha256'])
                            saved=await call('bsa_read_artifact',args)
                            raw=saved['content'].encode('utf-8') if saved['encoding']=='utf-8' else base64.b64decode(saved['content'])
                            self.assertEqual(hashlib.sha256(raw).hexdigest(),row['sha256'])
                            self.assertEqual(raw,(root/'engineering-run/workflow'/row['path']).read_bytes())
                        for changed in [dict(artifact='../brief.md'),dict(artifact='diagnosis.json'),dict(workflow_sha256='0'*64)]:
                            self.assertTrue((await session.call_tool('bsa_read_artifact',{**args,**changed})).isError)
                        artifact=root/'engineering-run/workflow'/args['artifact'];original_bytes=artifact.read_bytes()
                        artifact.write_bytes(original_bytes+b'changed')
                        try:self.assertTrue((await session.call_tool('bsa_read_artifact',args)).isError)
                        finally:artifact.write_bytes(original_bytes)

                        blocked=await call('bsa_execute_workflow',dict(plan='project/plan.json',out='uninterpreted-run'))
                        self.assertFalse(blocked['execution_pass']);self.assertFalse(blocked['design_accepted'])
                        resources=await session.list_resources()
                        self.assertIn('bsa://guide',[str(r.uri) for r in resources.resources])
                        source_guide=await session.read_resource('bsa://source-guide')
                        self.assertIn('bsa.visual-transcription/1',source_guide.contents[0].text)
                        reference_guide=await session.read_resource('bsa://reference-guide')
                        self.assertIn('bsa_reference_catalogue',reference_guide.contents[0].text)
                        recovery_guide=await session.read_resource('bsa://recovery-guide')
                        self.assertIn('bsa_recover_pump_catalogue',recovery_guide.contents[0].text)
                        skill=await session.read_resource('bsa://skills/building-services-design')
                        self.assertIn('building-services-design',skill.contents[0].text)
                        outside=await session.call_tool('bsa_read_source_plan',dict(plan=str(root/'project/plan.json')))
                        self.assertTrue(outside.isError)
            (root/'protocol.json').write_text(json.dumps(dict(sdk_version=importlib.metadata.version('mcp'),initialize=initialized,
                tools=[tool.model_dump(mode='json') for tool in tools],calls=records,rejected_paths=rejections,
                blank_interpretation_rejected=blank.isError,absolute_path_rejected=outside.isError,
                page_preview=preview,visual_transcription=transcription,references=references,engineering_verification=checked,uninterpreted_execution_pass=blocked['execution_pass'],design_accepted=False),indent=2),encoding='utf-8')


    @unittest.skipUnless(shutil.which('pdftoppm'),'requires host Poppler')
    async def test_real_generated_pdf_page_matches_recorded_workflow(self):
        from unittest.mock import patch
        from pypdf import PdfWriter
        from pypdf.generic import DecodedStreamObject
        from bsa.electrical_project import run as electrical_run
        from bsa.workflow import execute
        with tempfile.TemporaryDirectory(dir=ROOT/'runs') as folder:
            root=Path(folder)
            for name in ['delivery-plan.json','delivery-brief.md','office-electrical/project.json']:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(ROOT/'examples'/name,target)
            def controlled_producer(project,out):
                # Generate a rendering fixture before the workflow inventories
                # outputs. No recorded hashes are rewritten; no native CAD or
                # engineering-report generation is implied by this test PDF.
                result=electrical_run(project,out)
                writer=PdfWriter();page=writer.add_blank_page(width=200,height=100)
                content=DecodedStreamObject();content.set_data(b'0 0 0 rg 10 10 50 30 re f\n')
                page.replace_contents(content)
                with (out/'controlled-rendering-fixture.pdf').open('wb') as stream:writer.write(stream)
                return result
            with patch('bsa.electrical_project.run',side_effect=controlled_producer):
                execute(root/'delivery-plan.json',root/'execution')
            await self.check_recorded_pdf(root,'delivery-plan.json','execution','preview')

    async def check_recorded_pdf(self,root,plan,out,target):
        renderer=shutil.which('pdftoppm')
        self.assertIsNotNone(renderer)
        params=StdioServerParameters(command=sys.executable,args=['-X','utf8','-m','bsa.mcp_server','--pdftoppm',renderer],cwd=str(ROOT),env={**os.environ,'BSA_PROJECT_ROOT':str(root),'PYTHONUTF8':'1'})
        async with stdio_client(params) as (read,write):
            async with ClientSession(read,write) as session:
                await session.initialize()
                inventory=await session.call_tool('bsa_artifact_index',dict(plan=plan,out=out))
                self.assertFalse(inventory.isError,str(inventory.content));index=inventory.structuredContent
                pdf=next(r for r in index['artifacts'] if r['suffix']=='.pdf')
                args=dict(plan=plan,out=out,artifact=pdf['path'],workflow_sha256=index['workflow_sha256'],page=1,target=target)
                result=await session.call_tool('bsa_render_artifact_page',args)
                self.assertFalse(result.isError,str(result.content));meta=result.structuredContent
                image=next(c for c in result.content if c.type=='image');raw=base64.b64decode(image.data)
                self.assertEqual(raw,(root/target/'page.png').read_bytes())
                from PIL import Image,ImageStat
                with Image.open(root/target/'page.png') as rendered:
                    self.assertAlmostEqual(rendered.width/rendered.height,2,delta=.01)
                    self.assertGreater(max(ImageStat.Stat(rendered).stddev),0)
                self.assertEqual(hashlib.sha256(raw).hexdigest(),meta['image_sha256'])
                self.assertEqual(meta['artifact_sha256'],pdf['sha256'])
                self.assertFalse(meta['design_accepted']);self.assertEqual(meta['visual_review'],'not_performed_by_renderer')
                rejected=[]
                for change in [dict(artifact='../outside.pdf'),dict(artifact='workflow.json'),dict(workflow_sha256='0'*64),dict(page=999),dict(target=target)]:
                    check=await session.call_tool('bsa_render_artifact_page',{**args,'target':target+'-rejected',**change})
                    self.assertTrue(check.isError);rejected.append(change)
                self.assertFalse((root/(target+'-rejected')).exists())
                (root/target/'protocol.json').write_text(json.dumps(dict(page=meta,rejections=rejected,design_accepted=False),indent=2),encoding='utf-8')

    async def test_real_pump_catalogue_recovery_uses_original_electrical_and_preserves_failure(self):
        persistent=os.environ.get('BSA_MCP_RECOVERY_TRIAL_OUT')
        if persistent:
            output=Path(persistent).resolve()
            if not output.is_relative_to(ROOT/'runs') or output.exists():raise ValueError('Fresh repository runs recovery trial required')
            output.mkdir(parents=True);directory=contextlib.nullcontext(str(output))
        else:directory=tempfile.TemporaryDirectory(dir=ROOT/'runs')
        with directory as folder:
            root=Path(folder);(root/'coupled').mkdir()
            shutil.copyfile(ROOT/'examples/water-riser/coupled-brief.md',root/'coupled/coupled-brief.md')
            records=[];references=[]
            params=StdioServerParameters(command=sys.executable,args=['-X','utf8','-m','bsa.mcp_server'],cwd=str(ROOT),env={**os.environ,'BSA_PROJECT_ROOT':str(root),'PYTHONUTF8':'1'})
            with (root/'server.log').open('w',encoding='utf-8') as errors:
                async with stdio_client(params,errlog=errors) as (read,write):
                    async with ClientSession(read,write) as session:
                        await session.initialize()
                        async def call(name,args):
                            result=await session.call_tool(name,args);self.assertFalse(result.isError,str(result.content))
                            records.append(dict(tool=name,arguments=args,result=result.model_dump(mode='json')))
                            return result.structuredContent
                        good=None;plan_spec=None
                        for name in ['electrical.json','model.json','network.json','binding.json','catalogue.json','geometry.json','policy.json','drawing-settings.json','pump-electrical-link.json','pump-curve.json','coupled-plan.json']:
                            path='examples/water-riser/'+name;index=await call('bsa_reference_catalogue',dict(kind='example',query=path))
                            row=next(r for r in index['references'] if r['path']==path)
                            resource=await session.read_resource(row['uri']);ref=json.loads(resource.contents[0].text)
                            self.assertEqual(hashlib.sha256(ref['content_utf8'].encode('utf-8')).hexdigest(),ref['sha256'])
                            references.append({k:v for k,v in ref.items() if k!='content_utf8'})
                            data=json.loads(ref['content_utf8'])
                            if name=='coupled-plan.json':plan_spec=data
                            if name=='pump-curve.json':
                                good=copy.deepcopy(data)
                                await call('bsa_save_json',dict(path='coupled/source-pump-curve.json',data=good))
                                for point in data['points']:point['total_pressure_rise_pa']*=.65
                                data['sources'][data['source']]+=' Explicit synthetic insufficient-pressure baseline control: pressures scaled by0.65; not actual equipment.'
                            await call('bsa_save_json',dict(path='coupled/'+name,data=data))
                        self.assertIsNotNone(good)
                        bad=copy.deepcopy(good)
                        for point in bad['points']:point['wire_to_water_efficiency']=.02 if point['flow_m3_s'] else 0
                        bad['sources'][bad['source']]+=' Explicit synthetic low-efficiency adverse electrical control; not manufacturer data.'
                        rows=[dict(id='preferred-low-efficiency',source='Synthetic adverse electrical input',preference=0,curve=bad),dict(id='eligible',source='Original synthetic source curve',preference=1,curve=good)]
                        catalogue=dict(objective='lowest declared preference among passing candidates',source='Declared synthetic supplied curves; no real product approval',candidates=rows)
                        await call('bsa_save_json',dict(path='coupled/pump-catalogue.json',data=catalogue))
                        original=await call('bsa_execute_workflow',dict(plan='coupled/coupled-plan.json',out='coupled/original-run'))
                        self.assertFalse(original['execution_pass'])
                        ready=original['recovery_schedule']['ready_tasks']
                        recoverable=[t['id'] for t in plan_spec['tasks'] if t['id'] in ready and t['kind']=='pump_operating_point']
                        self.assertEqual(recoverable,['pump']);pump_task=recoverable[0]
                        before=(root/'coupled/coupled-plan.json').read_bytes();failure=(root/'coupled/original-run/workflow.json').read_bytes()
                        recovered=await call('bsa_recover_pump_catalogue',dict(plan='coupled/coupled-plan.json',original_run='coupled/original-run',task=pump_task,catalogue='coupled/pump-catalogue.json',target='coupled/selected-plan.json',out='coupled/selection',electrical_task='coupled'))
                        self.assertEqual(recovered['screening']['selected']['id'],'eligible')
                        rejected=recovered['screening']['candidates'][0]
                        self.assertTrue(rejected['numerical_checks_pass']);self.assertEqual(rejected['electrical']['status'],'fail')
                        checked=await call('bsa_verify_pump_recovery',dict(out='coupled/selection'))
                        self.assertTrue(checked['integrity_pass']);self.assertTrue(checked['full_plan_executed']);self.assertFalse(checked['design_accepted'])
                        diagnosis=await call('bsa_diagnose_workflow',dict(plan='coupled/selected-plan.json',out='coupled/selection/replay/workflow'))
                        self.assertTrue(all(t['status']=='pass' for t in diagnosis['tasks']),
                            json.dumps(diagnosis['tasks'],default=str))
                        catalogue['candidates']=rows[:1]
                        await call('bsa_save_json',dict(path='coupled/no-eligible-catalogue.json',data=catalogue))
                        stopped=await call('bsa_recover_pump_catalogue',dict(plan='coupled/coupled-plan.json',original_run='coupled/original-run',task=pump_task,catalogue='coupled/no-eligible-catalogue.json',target='coupled/no-selected-plan.json',out='coupled/selection-none',electrical_task='coupled'))
                        self.assertEqual(stopped['status'],'no_feasible_candidate')
                        negative=await call('bsa_verify_pump_recovery',dict(out='coupled/selection-none'))
                        self.assertTrue(negative['integrity_pass']);self.assertFalse(negative['full_plan_executed'])
                        self.assertFalse((root/'coupled/no-selected-plan.json').exists());self.assertFalse((root/'coupled/selection-none/replay').exists())
                        policy=dict(schema='bsa.recovery-policy/1',max_steps=3,actions=[dict(task='pump',catalogue='pump-catalogue.json',electrical_task='coupled')])
                        await call('bsa_save_json',dict(path='coupled/recovery-policy.json',data=policy))
                        controlled=await call('bsa_run_recovery',dict(plan='coupled/coupled-plan.json',original_run='coupled/original-run',policy='coupled/recovery-policy.json',out='coupled/controller'))
                        self.assertEqual(len(controlled['steps']),1);self.assertEqual(controlled['steps'][0]['selected'],'eligible')
                        proof=await call('bsa_verify_recovery',dict(out='coupled/controller'))
                        self.assertTrue(proof['integrity_pass']);self.assertTrue(proof['execution_pass']);self.assertFalse(proof['design_accepted'])
                        policy['actions'][0]['catalogue']='no-eligible-catalogue.json'
                        await call('bsa_save_json',dict(path='coupled/recovery-negative-policy.json',data=policy))
                        controlled_negative=await call('bsa_run_recovery',dict(plan='coupled/coupled-plan.json',original_run='coupled/original-run',policy='coupled/recovery-negative-policy.json',out='coupled/controller-none'))
                        self.assertEqual(controlled_negative['status'],'no_feasible_candidate')
                        self.assertEqual((await call('bsa_verify_recovery',dict(out='coupled/controller-none')))['steps'],1)
                        self.assertEqual(before,(root/'coupled/coupled-plan.json').read_bytes());self.assertEqual(failure,(root/'coupled/original-run/workflow.json').read_bytes())
            (root/'protocol.json').write_text(json.dumps(dict(calls=records,references=references,positive=checked,negative=negative,diagnosis=diagnosis,
                original_plan_and_failed_run_preserved=True,design_accepted=False),indent=2),encoding='utf-8')


class MCPWorkerTests(unittest.TestCase):
    def test_unknown_worker_operation_cannot_become_a_command(self):
        result=subprocess.run([sys.executable,'-X','utf8','-m','bsa.mcp_worker'],input=json.dumps(dict(operation='os.system',args=['untrusted document command'],kwargs={})),text=True,encoding='utf-8',capture_output=True,cwd=ROOT)
        self.assertEqual(result.returncode,2)
        self.assertFalse(json.loads(result.stdout)['ok'])


if __name__=='__main__':unittest.main()
