"""Thin existing-workflow/MCP composition; no second retrieval engine."""
import json
from pathlib import Path

from ..module_contract import read_json
from ..workflow_methods import method_paths as workflow_methods
from ..source_refs import file_hash, reference, resolve_reference
from ..workspace import ROOT
from . import corpus as index
from .. import documents
from ..project_data.workflow import verify as verify_data
from .manifest import load
from .extraction import project_context

KINDS = {'knowledge_index', 'knowledge_query'}
SCOPE = 'Source-bound knowledge lookup only; matching is not applicability or engineering acceptance'


def input_ownership(root,plan,input_hashes):
    """Capture the existing validated task closure, not an independently maintained source list."""
    tasks={}
    for position,task in enumerate(plan['tasks']):
        if task['kind'] not in KINDS:continue
        files=inputs(root,plan,task,plan['tasks'][:position])
        names=sorted(str(Path(p).resolve()) for p in files)
        if any(input_hashes.get(name)!=file_hash(name) for name in names):
            raise ValueError('Knowledge ownership differs from original workflow input pins')
        tasks[task['id']]=names
    return dict(schema='bsa.knowledge-input-ownership/1',tasks=tasks,runtime=index.runtime())


def saved_ownership(report,plan):
    """Read a hash-bound historical workflow without requiring changed sources to replay."""
    data=report.get('knowledge_input_ownership')
    if data is None:return {}
    expected={t['id'] for t in plan['tasks'] if t['kind'] in KINDS}
    if not isinstance(data,dict) or set(data)!={'schema','tasks','runtime'} or data['schema']!='bsa.knowledge-input-ownership/1' or not isinstance(data['tasks'],dict) or set(data['tasks'])!=expected:
        raise ValueError('Exact knowledge task ownership coverage required')
    if not isinstance(data['runtime'],dict) or set(data['runtime'])!={'sqlite','python','binary_sha256'}:
        raise ValueError('Recorded knowledge runtime required')
    for names in data['tasks'].values():
        if not isinstance(names,list) or not names or any(not isinstance(p,str) for p in names) or names!=sorted(set(names)):
            raise ValueError('Unique sorted knowledge input paths required')
        for name in names:
            if not Path(name).is_absolute() or str(Path(name).resolve())!=name or name not in report['inputs']:
                raise ValueError('Knowledge ownership must refer to original workflow input pins')
    return {name:set(paths) for name,paths in data['tasks'].items()}


def manifest_inputs(path):
    manifest = load(path)
    files = {Path(path).resolve(), *[ROOT/p for p in index.methods()]}
    if manifest['project_context'] is not None:
        files.add(resolve_reference(manifest['project_context']))
    for row in manifest['sources']:
        if row['kind'] == 'git_reference':
            from .extraction import passages
            passages(row, project_context(manifest), verify_data=verify_data, documents=documents)  # immutable, bounded Git blob read
            continue
        source = resolve_reference(row['source'])
        files.add(source)
        if row['kind'] == 'project_inputs':
            from ..provider_workflow import verify_result
            checked = verify_data(source.parent)
            files.update(source.parent.iterdir())
            producer = resolve_reference(checked['source_result'])
            result = verify_result(producer)
            files.add(producer)
            files.update(Path(p) for p in result['inputs'])
            files.update(producer.parent/p for p in result['artifacts'])
    return files


def producer(task, earlier):
    parent = next((t for t in earlier if t['id'] == task.get('depends_on')), None)
    if parent is None or parent['kind'] != 'knowledge_index':
        raise ValueError('Knowledge query requires an earlier knowledge index producer')
    return parent


def selected(root, task, earlier, run_directory=None):
    from ..workflow_sources import local_path
    if task['kind'] == 'knowledge_index':
        return local_path(root, task.get('manifest')), None
    if bool(task.get('depends_on')) == bool(task.get('index_receipt')):
        raise ValueError('Knowledge query needs exactly one earlier index or explicit saved index receipt')
    if task.get('depends_on'):
        parent = producer(task, earlier)
        return local_path(root, parent.get('manifest')), Path(run_directory)/parent['id'] if run_directory is not None else None
    receipt = local_path(root, task['index_receipt'])
    if receipt.name != 'receipt.json':
        raise ValueError('Explicit saved index receipt.json required')
    index.verify(receipt.parent, verify_data=verify_data, documents=documents)
    return resolve_reference(read_json(receipt)['manifest']), receipt.parent


def query_arguments(root, plan, task):
    from ..workflow_sources import local_path
    options = task.get('query')
    if not isinstance(options, dict) or 'text' not in options or set(options)-{'text','role','discipline','jurisdiction','limit','include_project_facts'}:
        raise ValueError('Explicit bounded knowledge query options required')
    args = dict(options)
    if options.get('include_project_facts') or options.get('role') == 'project_input':
        args['expected_context'] = local_path(root, plan.get('project_context'))
    return args


def inputs(root, plan, task, earlier):
    common = {'id','kind','description','requires_pass'}
    extra = {'manifest'} if task['kind'] == 'knowledge_index' else {'query','depends_on','index_receipt'}
    if set(task)-common-extra:
        raise ValueError('Knowledge task contains replacement inputs or unsupported fields')
    manifest_path, folder = selected(root, task, earlier)
    files = manifest_inputs(manifest_path) | workflow_methods()
    if folder is not None:
        files.update(folder.iterdir())
    corpus = project_context(load(manifest_path))
    if corpus is not None:
        from ..project_data.context import load as load_context
        from ..workflow_sources import local_path
        context_path = local_path(root, plan.get('project_context'))
        declared = load_context(context_path)
        if any(corpus[k] != declared[k] for k in ('project_id','scenario_id')):
            raise ValueError('Knowledge corpus context differs from workflow project/scenario')
        files.add(context_path)
    if task['kind'] == 'knowledge_query':
        args = query_arguments(root, plan, task)
        if folder is not None:
            index.query(folder, verify_data=verify_data, documents=documents, **args)  # reuse exact validation for a saved index
    return files


def run(root, plan, task, run_directory):
    manifest_path, source = selected(root, task, plan['tasks'], run_directory)
    folder = Path(run_directory)/task['id']
    if task['kind'] == 'knowledge_index':
        index.build(manifest_path, folder, verify_data=verify_data, documents=documents)
    else:
        result = index.query(source, verify_data=verify_data, documents=documents, **query_arguments(root, plan, task))
        folder.mkdir()
        (folder/'query.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    return dict(scope=SCOPE, design_accepted=False)


def facts(result):
    result = dict(result)
    del result['sql_seconds']  # observation only; every citation/value is compared
    return result


def verify_outputs(root, plan, run_directory, states, input_hashes=None):
    for position, task in enumerate(plan['tasks']):
        if task['kind'] not in KINDS or task['id'] not in states:
            continue
        if input_hashes is not None:
            required = inputs(root, plan, task, plan['tasks'][:position])
            if any(input_hashes.get(str(p)) != file_hash(p) for p in required):
                raise ValueError('Knowledge workflow lost source, context or method pins')
        folder = Path(run_directory)/task['id']
        status = states[task['id']]['status']
        if not folder.exists():
            if status == 'pass':
                raise ValueError('Passing knowledge task has no output')
            continue
        if status != 'pass':
            if status == 'fail':
                continue  # retain partial failure evidence; never promote it to an index
            raise ValueError('Knowledge output contradicts workflow status')
        manifest_path, source = selected(root, task, plan['tasks'][:position], run_directory)
        if task['kind'] == 'knowledge_index':
            index.verify(folder, verify_data=verify_data, documents=documents)
            if read_json(folder/'receipt.json')['manifest'] != reference(manifest_path):
                raise ValueError('Knowledge index differs from declared workflow manifest')
        else:
            if task.get('depends_on') and states[task['depends_on']]['status'] != 'pass':
                raise ValueError('Knowledge query upstream index did not pass')
            if {p.name for p in folder.iterdir()} != {'query.json'} or (folder/'query.json').is_symlink():
                raise ValueError('Exact regular-file knowledge query output required')
            actual = read_json(folder/'query.json')
            if facts(actual) != facts(index.query(source, verify_data=verify_data, documents=documents, **query_arguments(root, plan, task))):
                raise ValueError('Saved knowledge query differs from declared query and original sources')
