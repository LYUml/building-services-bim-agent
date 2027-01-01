"""Reuse existing workflow receipts/provider verifiers, never transfer acceptance."""
import json
from pathlib import Path
import re
import sys

from ..module_contract import read_json
from ..source_refs import file_hash, reference, resolve_reference
from ..workspace import ROOT, allowed, intake_output

SCHEMA = 'bsa.change-checkpoint/2'
SCOPE = 'Declared source/method/artifact correspondence and conservative dependencies; no engineering acceptance or authenticated provenance'
VERIFICATION = 'Original module verifier passed before and after byte-preserving copy'
REUSABLE_PROVIDERS={'bsa.single-phase-circuits','bsa.classified-air-allocation'}


def write(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)+'\n', encoding='utf-8')


def methods():
    package = ROOT / 'src/bsa'
    files = [
        *(package / 'changes').glob('*.py'),
        *Path(__file__).parent.glob('change_*.py'),
        *(package / 'engineering_data' / name for name in ('inputs.py', 'quantities.py', 'model.py')),
        *(package / 'project_data' / name for name in ('parameter_catalogue.py', 'quantities.py', 'model.py')),
        *(package / '_platform' / name for name in ('workspace.py', 'doctor.py', 'project_inputs.py', 'schema_validation.py')),
        *(package / '_workflow' / name for name in ('source_refs.py', 'change_access.py', 'workflow_context.py', 'workflow_checks.py')),
        package / '_power/single_phase_inputs.py',
    ]
    return {p.relative_to(ROOT).as_posix():file_hash(p) for p in sorted(files)}


def environment(providers):
    from ..doctor import check
    extras=['modules']+(['spatial'] if 'bsa.classified-air-allocation' in providers else [])
    inspected=check(extras=extras)
    return dict(python=sys.version,python_binary_sha256=file_hash(sys.executable),
        requirements_sha256=file_hash(ROOT/'pyproject.toml'),packages=inspected['packages'],
        ready=inspected['status']=='direct_requirements_ready',
        scope='Selected direct pinned distribution versions and Python binary; in-place transitive package edits are not authenticated')


def load(folder):
    folder = Path(folder).resolve()
    if not intake_output(folder):
        raise ValueError('Checkpoint outside selected workspace')
    receipt = read_json(folder/'receipt.json')
    if set(receipt)!={'schema','workflow','source_plan','artifacts','methods','runtime','scope','design_accepted'} or receipt['schema'] not in ('bsa.change-checkpoint/1',SCHEMA) or receipt['scope']!=SCOPE or receipt['design_accepted'] is not False:
        raise ValueError('Exact unaccepted change checkpoint required')
    # The old plan may change; the original workflow record must remain intact.
    original = resolve_reference(receipt['workflow'])
    report = read_json(original)
    if file_hash(folder/'workflow.json') != receipt['workflow']['sha256']:
        raise ValueError('Checkpoint workflow archive differs from original record')
    plan = read_json(folder/'plan.json')
    if file_hash(folder/'plan.json') != receipt['source_plan']['sha256'] or report['source_plan']['sha256'] != receipt['source_plan']['sha256']:
        raise ValueError('Archived plan differs from original workflow identity')
    # Validate the normalized source-plan path without requiring its old bytes.
    spec = dict(receipt['source_plan'])
    if spec['workspace'] not in ('tool','project') or not isinstance(spec['path'],str) or '\\' in spec['path'] or ':' in spec['path'] or any(x in ('','.','..') for x in spec['path'].split('/')):
        raise ValueError('Normalized original source plan required')
    from ..workspace import project_root
    base = ROOT if spec['workspace']=='tool' else project_root()
    if base is None:
        raise ValueError('Original project workspace unavailable')
    original_plan = (base/spec['path']).resolve()
    if not original_plan.is_relative_to(base) or not allowed(original_plan) or str(original_plan)!=report['source_plan']['path']:
        raise ValueError('Original plan path differs from saved workflow')
    expected = {'plan.json','workflow.json'}
    modules = {}
    ids = set()
    for task in plan['tasks']:
        name = task.get('id')
        if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9_-]+',name) or name in ids:
            raise ValueError('Unique path-safe archived task IDs required')
        ids.add(name)
        key = name+'/result.json'
        if task['kind']=='module_analysis' and not task.get('depends_on') and key in report['artifact_hashes']:
            archive = 'module-'+name+'.json'
            expected.add(archive)
            if file_hash(folder/archive) != report['artifact_hashes'][key]:
                raise ValueError('Module archive differs from original workflow artifact')
            modules[name]=read_json(folder/archive)
            from .change_parameters import PROVIDERS,paths,archived
            if receipt['schema']==SCHEMA and modules[name]['provider']['id'] in PROVIDERS:
                expected.update(paths(name));archived(folder,name,modules[name])
    if set(receipt['artifacts'])!=expected or {p.name for p in folder.iterdir()}!=expected|{'receipt.json'} or any(p.is_symlink() or not p.is_file() for p in folder.iterdir()):
        raise ValueError('Exact regular-file checkpoint inventory required')
    if any(file_hash(folder/name)!=sha for name,sha in receipt['artifacts'].items()):
        raise ValueError('Checkpoint archive changed')
    if report.get('knowledge_input_ownership') is not None:
        from ..project_corpus.workflow import saved_ownership
        saved_ownership(report,plan)
    return receipt, plan, report, modules, original_plan, original.parent


def category(path):
    path=Path(path)
    if path.is_relative_to(ROOT/'src') or path.is_relative_to(ROOT/'contracts'):
        return 'method_or_contract'
    return 'source_or_runtime'


def impact(folder, *, validate_plan, plan=None,parameter_offset=0,parameter_limit=50):
    if type(parameter_offset) is not int or parameter_offset<0 or type(parameter_limit) is not int or not 1<=parameter_limit<=100:
        raise ValueError('Bounded parameter pagination required')
    receipt, old_plan, report, modules, original_plan, run = load(folder)
    current_plan = original_plan if plan is None else Path(plan).resolve()
    if not allowed(current_plan) or current_plan.parent!=original_plan.parent:
        raise ValueError('Current plan must remain in the original selected project directory')
    old_inputs={**report['inputs'],**report.get('runtime_inputs',{})}
    global_paths=set(old_inputs)-{str(original_plan)}
    ownership={}
    for task_id, result in modules.items():
        own=set(result['inputs'])
        if all(old_inputs.get(p)==sha for p,sha in result['inputs'].items()):
            ownership[task_id]=own
            global_paths-=own
    knowledge_ownership={};knowledge_runtime_changed=False
    if report.get('knowledge_input_ownership') is not None:
        from ..project_corpus.workflow import saved_ownership
        from ..project_corpus.corpus import runtime as knowledge_runtime
        knowledge_ownership=saved_ownership(report,old_plan)
        knowledge_runtime_changed=report['knowledge_input_ownership']['runtime']!=knowledge_runtime()
        ownership.update(knowledge_ownership)
        for own in knowledge_ownership.values():
            # Shared framework/contracts keep their previous global gates.
            local={p for p in own if category(p)!='method_or_contract' or Path(p).is_relative_to(ROOT/'src/bsa/knowledge')}
            global_paths-=local
    if old_plan.get('project_context'):
        global_paths.add(str((original_plan.parent/old_plan['project_context']).resolve()))
    changes=[]
    changed=set()
    for name,before in old_inputs.items():
        path=Path(name)
        after=file_hash(path) if path.is_file() else None
        if before!=after:
            changed.add(name)
            changes.append(dict(path=name,before=before,after=after,kind=category(path)))
    error=None
    current_inputs=set()
    try:
        current,current_inputs=validate_plan(current_plan)
    except (ValueError,OSError,KeyError,TypeError) as exc:
        error=str(exc)
        try:current=read_json(current_plan)
        except (ValueError,OSError):current={}
    if not isinstance(current,dict):current={}
    for path in sorted(current_inputs):
        if str(path) not in old_inputs:
            changes.append(dict(path=str(path),before=None,after=file_hash(path),kind='added_'+category(path)))
    current_rows=current.get('tasks',[])
    if not isinstance(current_rows,list):current_rows=[]
    current_tasks={t['id']:t for t in current_rows if isinstance(t,dict) and isinstance(t.get('id'),str)}
    previous={t['id']:t for t in old_plan['tasks']}
    metadata_changed={k:v for k,v in old_plan.items() if k!='tasks'}!={k:v for k,v in current.items() if k!='tasks'}
    detector_changed=receipt['methods']!=methods()
    runtime=environment({result['provider']['id'] for result in modules.values()})
    runtime_changed=receipt['runtime']!=runtime
    recipe_changes={name for name in set(previous)|set(current_tasks) if previous.get(name)!=current_tasks.get(name)}
    rows={}
    for task in old_plan['tasks']:
        name=task['id']; reasons=[]
        parents=list(dict.fromkeys([task[k] for k in ('depends_on','ifc_from','junction_from','connector_from') if task.get(k)]+task.get('requires_pass',[])))
        direct=ownership.get(name,set(old_inputs))
        touched=sorted(changed & (direct|global_paths)-{str(original_plan)})
        if touched:reasons.append('pinned_inputs_changed')
        if metadata_changed:reasons.append('brief_context_or_requirements_changed')
        if detector_changed:reasons.append('change_detector_method_changed')
        if runtime_changed:reasons.append('upstream_environment_changed')
        if knowledge_runtime_changed and name in knowledge_ownership:reasons.append('knowledge_runtime_changed')
        if error:reasons.append('current_plan_invalid')
        if name in recipe_changes:reasons.append('task_recipe_changed')
        if name not in ownership and recipe_changes:reasons.append('conservative_unknown_task_recipe_impact')
        upstream=[p for p in parents if p not in rows or rows[p]['invalidated']]
        if upstream:reasons.append('upstream_invalidated')
        artifacts=[]
        prefix=name+'/'
        for key,before in report['artifact_hashes'].items():
            if key.startswith(prefix):
                path=run/key
                if not path.is_file() or file_hash(path)!=before:artifacts.append(key)
        if name in modules:
            expected={key[len(prefix):] for key in report['artifact_hashes'] if key.startswith(prefix)}
            actual={p.relative_to(run/name).as_posix() for p in (run/name).rglob('*') if p.is_file()}
            if actual!=expected:artifacts.append(name+'/(inventory changed)')
        if artifacts:reasons.append('artifact_changed')
        result=modules.get(name)
        reusable=bool(result is not None and not reasons and name in ownership and report['tasks'][name]['status']=='pass' and result['execution']['status']=='completed' and result['provider']['id']==task.get('provider') and result['provider']['id'] in REUSABLE_PROVIDERS)
        rows[name]=dict(kind=task['kind'],invalidated=bool(reasons),reasons=reasons,changed_inputs=touched,
            upstream_invalidated=upstream,changed_artifacts=artifacts,reuse_eligible=reusable,
            reuse_scope='Independent numerical module; original provider verification still required' if reusable else 'Full original execution required or reference-only unchanged artifact',
            input_ownership='verified_knowledge_closure' if name in knowledge_ownership else 'verified_module_inputs' if name in ownership else 'conservative_workflow_inputs',
            design_accepted=False)
        if result is not None:
            from .change_parameters import PROVIDERS,compare
            if receipt['schema']==SCHEMA and result['provider']['id'] in PROVIDERS and name in current_tasks:
                rows[name]['parameter_changes']=compare(folder,name,result,current_tasks[name],current_plan.parent,offset=parameter_offset,limit=parameter_limit)
            else:rows[name]['parameter_changes']=dict(status='not_recorded',scope='Legacy checkpoint or unsupported primary-input adapter')
    for name in set(current_tasks)-set(previous):
        rows[name]=dict(kind=current_tasks[name]['kind'],invalidated=True,reasons=['new_task'],changed_inputs=[],upstream_invalidated=[],changed_artifacts=[],reuse_eligible=False,design_accepted=False)
    return dict(schema='bsa.change-impact/1',checkpoint=reference(Path(folder)/'receipt.json'),current_plan=reference(current_plan),
        plan_valid=error is None,validation_error=error,changes=changes,tasks=rows,
        upstream_environment=dict(changed=runtime_changed,before=receipt['runtime'],after=runtime),
        scope=SCOPE,limits='Unknown task input ownership uses conservative whole-workflow pins; no automatic plan/source edits or acceptance transfer',design_accepted=False)


def verify_reuse(out, *, validate_plan):
    out=Path(out).resolve()
    if not intake_output(out):raise ValueError('Selected reuse workspace required')
    data=read_json(out/'receipt.json')
    detached=data.get('schema')=='bsa.module-reuse/2'
    fields={'schema','impact','source_result','artifacts','verification','scope','design_accepted'}|({'module_result'} if detached else set())
    if set(data)!=fields or data['schema'] not in ('bsa.module-reuse/1','bsa.module-reuse/2') or data['scope']!=SCOPE or data['verification']!=VERIFICATION or data['design_accepted'] is not False:
        raise ValueError('Versioned unaccepted module reuse receipt required')
    inventory={'receipt.json'} if detached else {'module','receipt.json'}
    if {p.name for p in out.iterdir()}!=inventory:raise ValueError('Exact reuse bundle required')
    module=resolve_reference(data['module_result']).parent if detached else out/'module'
    if detached:
        from ..workspace import project_root
        root=ROOT if data['module_result']['workspace']=='tool' else project_root()
        declared=root/data['module_result']['path']
        if declared!=declared.resolve():raise ValueError('Reused module reference traverses a link or junction')
    if detached and (Path(data['module_result']['path']).name!='result.json' or module.is_relative_to(out) or out.is_relative_to(module)):
        raise ValueError('Separate canonical module result required')
    if any(p.is_symlink() or getattr(p,'is_junction',lambda:False)() for p in [module,out/'receipt.json',*module.rglob('*')]):
        raise ValueError('Exact regular-file reuse bundle required')
    assessed=data['impact']
    folder=resolve_reference(assessed['checkpoint']).parent
    plan=resolve_reference(assessed['current_plan'])
    if assessed!=impact(folder, plan=plan, validate_plan=validate_plan):
        raise ValueError('Reuse assessment changed')
    source=resolve_reference(data['source_result'])
    task_id=source.parent.name
    _,_,_,_,_,run=load(folder)
    if source!=run/task_id/'result.json' or not assessed['tasks'].get(task_id,{}).get('reuse_eligible'):
        raise ValueError('Reuse source differs from eligible checkpoint task')
    from ..provider_workflow import verify_result
    verify_result(source);verify_result(module/'result.json')
    base=module if detached else out
    expected={p.relative_to(base).as_posix():file_hash(p) for p in module.rglob('*') if p.is_file()}
    if expected!=data['artifacts']:
        raise ValueError('Reused module artifacts changed')
    if any(file_hash(base/name)!=file_hash(source.parent/(Path(name) if detached else Path(name).relative_to('module'))) for name in expected):
        raise ValueError('Reused bytes differ from original source module')
    return dict(integrity_pass=True,files=len(expected),scope=SCOPE,design_accepted=False)
