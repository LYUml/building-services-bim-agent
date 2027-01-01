"""Thin compatibility boundary between existing workflow plans and public modules."""
from pathlib import Path
import json
from . import module_contract
from .project_inputs import same_json
from .host_runtime import parse_provider_options as parse_provider_options
from .source_refs import file_hash as digest
from .workspace import ROOT
from .module_runtime import method_paths, run as execute_provider
from .provider_workflow import verify_result
from .provider_workflow import get_provider
from .workspace import allowed
from .workflow_artifacts import authored_model as authored_model, inherited_sources, result_path as result_path, template_roles
from .module_fan import bound_air_context as bound_air_context

from .workflow_artifacts import (
    DIRECT_PROVIDERS, RULE_PROVIDERS, check_allocation_selection, execution_status as execution_status,
    selected_rule_provider as selected_rule_provider, selection_record,
    validate_selection, verify_selected_result,
)


def run_rule_provider(request, provider, out, *, runtime, disabled):
    if provider not in RULE_PROVIDERS.values():
        raise ValueError("Expected a registered rule provider")
    from .provider_workflow import rule_run
    contract = get_provider(provider)
    return execute_provider(request, rule_run.bind(contract), out, runtime=runtime, disabled=disabled)


def host_selection(tasks, overrides=None, disabled=()):
    """Validate trusted host choices separately from source plan task data."""
    record = selection_record(tasks, overrides, disabled)
    for provider in [*record["providers"].values(), *record["disabled_providers"]]:
        get_provider(provider)
    return record


def selection_inputs(tasks,root,selection):
    validate_selection(tasks, selection)
    host_selection(tasks, selection["providers"], selection["disabled_providers"])
    paths=set()
    for task in tasks:
        if task['kind'] in DIRECT_PROVIDERS and task['id'] in selection['providers']:
            from . import module_air_allocation
            paths.update(method_paths(get_provider(selection['providers'][task['id']])))
            paths.add(Path(module_air_allocation.__file__).resolve())
        if task['kind'] in ('module_exchange','module_authoring','module_analysis'):
            paths.update(inputs(Path(root)/task['request'],selection['providers'].get(task['id'],task['provider']),inherited=bool(task.get('depends_on'))))
        elif task['kind'] in RULE_PROVIDERS:
            provider=selected_rule_provider(task,selection)
            if provider:paths.update(method_paths(get_provider(provider)))
    return paths


def inherited_request(task, tasks, root, run, *, authoring=None):

    template = (Path(root) / task['request']).resolve()
    inputs(template, task['provider'], inherited=True)
    producer = next(t for t in tasks if t['id'] == task['depends_on'])
    authored = None
    if producer["kind"] == "module_authoring":
        path = result_path(run, producer)
        authored = verify_result(path) if authoring is None else authoring[path].check(path)
    return inherited_sources(task, producer, template, run, authored)


def materialize(task,tasks,root,run, *, authoring=None):
    destination,request=inherited_request(task,tasks,root,run,authoring=authoring)
    destination.parent.mkdir(parents=True,exist_ok=False)
    destination.write_text(json.dumps(request,indent=2),encoding='utf-8')
    return destination


def verify_selection(tasks,run,selection,root=None,report_tasks=None,*,validate_plan=None):
    """Bind selected provider and disabled state to actual retained module results."""
    for task in tasks:
        if task["kind"] == "air_allocation":
            check_allocation_selection(Path(run) / task["id"], task["id"] in selection["providers"])
        if task['kind']=='air_allocation' and task['id'] in selection['providers']:
            from .module_air_allocation import verify
            folder=Path(run)/task['id']
            if folder.exists():
                if root is None:raise ValueError('Allocation source plan directory required')
                verify(Path(root)/task['project'],folder,selection['providers'][task['id']] in selection['disabled_providers'],None if report_tasks is None else report_tasks[task['id']]['status'])
        if task['kind'] not in ('module_exchange','module_authoring','module_analysis'):continue
        path=result_path(run,task)
        if not path.is_file():continue
        if task.get('depends_on'):
            if root is None:raise ValueError('Source plan directory required for inherited module verification')
            destination,expected=inherited_request(task,tasks,root,run)
            if not same_json(module_contract.read_json(destination), expected):
                raise ValueError('Materialized module request differs from saved producer')
        status = None if report_tasks is None else report_tasks[task["id"]]["status"]
        verify_selected_result(task, selection, verify_result(path, validate_plan=validate_plan), status)


def inputs(request_path,provider_id,*,inherited=False):
    request_path=Path(request_path).resolve()
    if not allowed(request_path):raise ValueError('Module requests require repository or explicit host-selected workspace')
    request=module_contract.validate(module_contract.read_json(request_path),'bsa.module-request/1')
    provider=get_provider(provider_id)
    if inherited:
        expected = template_roles(request['capability'])
        if request['capability']!=provider.CAPABILITY or set(request['sources'])!=expected:raise ValueError('Inherited module template has wrong source roles;replacement IFC forbidden')
    else:provider.validate_request(request)
    paths={request_path,Path(__file__),*method_paths(provider)}
    if provider.CAPABILITY == 'authoring.ifc.bim':
        from .ifc_model_evidence import authoring_methods
        paths.update(authoring_methods())
    for row in request['sources'].values():
        if Path(row['path']).is_absolute():raise ValueError('Relative module sources required')
        path=(request_path.parent/row['path']).resolve()
        if not allowed(path) or not path.is_file() or digest(path)!=row['sha256']:raise ValueError('Module source missing,changed or outside selected workspace')
        paths.add(path)
    return paths
