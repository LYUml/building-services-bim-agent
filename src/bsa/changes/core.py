"""Create checkpoints and replay numerical results against current workflow plans."""
from pathlib import Path
import shutil

from ..module_contract import read_json
from ..source_refs import file_hash, reference
from ..workspace import allowed, intake_output
from ..workflow_verification import change_assessment as assessment
from ..workflow_verification.change_assessment import (
    REUSABLE_PROVIDERS as REUSABLE_PROVIDERS, SCHEMA, SCOPE, VERIFICATION,
    environment, load, methods, write,
)


def impact(folder, *, plan=None, parameter_offset=0, parameter_limit=50):
    from ..workflow_checks import validate_plan
    return assessment.impact(folder, validate_plan=validate_plan, plan=plan,
                             parameter_offset=parameter_offset, parameter_limit=parameter_limit)


def verify_reuse(out):
    from ..workflow_checks import validate_plan
    return assessment.verify_reuse(out, validate_plan=validate_plan)


def checkpoint(run, out):
    from ..workflow_checks import verify
    run, out = Path(run).resolve(), Path(out).resolve()
    if not allowed(run) or not intake_output(out) or out.exists() or out.is_relative_to(run) or run.is_relative_to(out):
        raise ValueError('Fresh checkpoint separate from original workflow required')
    checked = verify(run)
    if not checked['integrity_pass']:
        raise ValueError('Current source-bound workflow required before taking a checkpoint')
    report_path = run/'workflow.json'
    report = read_json(report_path)
    source = report.get('source_plan')
    if not source:
        raise ValueError('Explicit original workflow plan required')
    plan = Path(source['path']).resolve()
    if not allowed(plan) or file_hash(plan) != source['sha256'] or out == plan or out in plan.parents:
        raise ValueError('Unchanged original plan and separate checkpoint required')
    plan_data=read_json(plan)
    context=None
    if plan_data.get('project_context'):
        from ..project_inputs import local_path
        from ..engineering_data.context import load as load_context
        context_path=local_path(plan.parent,plan_data['project_context'])
        if {**report['inputs'],**report.get('runtime_inputs',{})}.get(str(context_path))!=file_hash(context_path):
            raise ValueError('Declared project context must be pinned by the original workflow')
        context=load_context(context_path)
    from ..modules import verify_result
    selected=[]
    for task in plan_data['tasks']:
        name=task['id']+'/result.json'
        if task['kind']=='module_analysis' and not task.get('depends_on') and name in report['artifact_hashes']:
            result=verify_result(run/name)
            if context and any(result[k]!=context[k] for k in ('project_id','scenario_id')):
                raise ValueError('Numerical module differs from declared project/scenario context')
            selected.append((task,name))
    runtime=environment({read_json(run/name)['provider']['id'] for _,name in selected})
    if not runtime['ready']:
        raise ValueError('Pinned numerical dependency profile must be ready before checkpointing')
    out.mkdir(parents=True)
    (out/'plan.json').write_bytes(plan.read_bytes())
    (out/'workflow.json').write_bytes(report_path.read_bytes())
    for task,name in selected:
        (out/('module-'+task['id']+'.json')).write_bytes((run/name).read_bytes())
        from ..workflow_verification.change_parameters import PROVIDERS,capture
        result=read_json(run/name)
        if result['provider']['id'] in PROVIDERS:capture(result,task['id'],out)
    files = {p.name:file_hash(p) for p in out.iterdir()}
    receipt = dict(schema=SCHEMA, workflow=reference(report_path), source_plan=reference(plan),
        artifacts=files, methods=methods(), runtime=runtime, scope=SCOPE, design_accepted=False)
    write(out/'receipt.json',receipt)
    load(out)
    return receipt


def reuse(folder, task_id, out, *, plan=None, module_out=None):
    assessed=impact(folder,plan=plan)
    if not assessed['tasks'].get(task_id,{}).get('reuse_eligible'):
        raise ValueError('Task is invalidated, incomplete or lacks a verified numerical reuse path')
    _,_,report,_,_,run=load(folder)
    source=run/task_id/'result.json'
    from ..modules import verify_result
    verified=verify_result(source)
    if any(p.is_symlink() or getattr(p,'is_junction',lambda:False)() for p in source.parent.rglob('*')):
        raise ValueError('Reuse requires regular source files/directories; no link traversal')
    out=Path(out).resolve()
    if not intake_output(out) or out.exists() or out.is_relative_to(run) or run.is_relative_to(out) or out.is_relative_to(Path(folder).resolve()):
        raise ValueError('Fresh reuse output separate from baseline and checkpoint required')
    detached=module_out is not None
    module=Path(module_out).resolve() if detached else out/'module'
    if detached and (not intake_output(module) or module.exists() or module.is_relative_to(run) or run.is_relative_to(module) or module.is_relative_to(Path(folder).resolve()) or module.is_relative_to(out) or out.is_relative_to(module)):
        raise ValueError('Fresh separate canonical module directory required')
    # Re-check the exact requested provider/source before copying, and verify after.
    pins={str(source):file_hash(source),**verified['inputs']}
    out.mkdir(parents=True)
    shutil.copytree(source.parent,module)
    verify_result(module/'result.json')
    if any(not Path(p).is_file() or file_hash(p)!=sha for p,sha in pins.items()) or impact(folder,plan=plan)!=assessed:
        raise ValueError('Reuse dependencies changed during copying')
    base=module if detached else out
    artifacts={p.relative_to(base).as_posix():file_hash(p) for p in module.rglob('*') if p.is_file()}
    receipt=dict(schema='bsa.module-reuse/2' if detached else 'bsa.module-reuse/1',impact=assessed,source_result=reference(source),artifacts=artifacts,
        verification=VERIFICATION,scope=SCOPE,design_accepted=False)
    if detached:receipt['module_result']=reference(module/'result.json')
    write(out/'receipt.json',receipt)
    verify_reuse(out)
    return receipt
