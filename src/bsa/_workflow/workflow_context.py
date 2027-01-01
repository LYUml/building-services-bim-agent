"""Reconcile the source plan, recorded tasks and retained engineering evidence."""

import json
from pathlib import Path

from .project_inputs import ProjectError
from .source_refs import file_hash as digest, resolve_reference
from .workflow_artifacts import required_selection, requirement_support
from .workflow_bindings import three_phase_model_bindings, three_phase_rule_bindings
from .workflow_modules import selection_inputs, verify_selection
from .workflow_sources import plan_documents, read_json
from .workflow_checks import validate_plan
from .workflow_checks import verify


def context(plan, root):
    """Load a review snapshot without importing the delivery report or execution runner."""
    from .requirements_binding import verify_report as verify_requirements

    plan, root = Path(plan).resolve(), Path(root).resolve()
    source, inputs = validate_plan(plan)
    inputs.add(plan)
    report = read_json(root / "workflow.json")
    if not isinstance(report, dict):
        raise ProjectError("Expected a workflow report")
    if report.get("source_plan") != dict(path=str(plan), sha256=digest(plan)):
        raise ProjectError("The original workflow source plan is required for review")
    inputs.update(Path(p) for p in verify_requirements(report, plan))
    if report.get("three_phase_source_bindings", []) != three_phase_rule_bindings(source["tasks"]):
        raise ProjectError("three-phase source bindings differ from plan")
    if report.get("three_phase_model_bindings", []) != three_phase_model_bindings(plan.parent, source["tasks"]):
        raise ProjectError("three-phase model bindings differ from plan")
    if report.get("unresolved_inputs", []) != source.get("unresolved_inputs", []):
        raise ProjectError("run unresolved input register differs from plan")
    selection = required_selection(source["tasks"], report)
    if selection is not None:
        inputs.update(selection_inputs(source["tasks"], plan.parent, selection))
        verify_selection(source["tasks"], root, selection, plan.parent, report.get("tasks", {}), validate_plan=validate_plan)
    if report.get("reuse") is not None:
        from .changes.workflow import pins as reuse_pins

        inputs.update(reuse_pins(resolve_reference(report["reuse"]["checkpoint"]).parent))
    if report.get("inputs") != {str(p): digest(p) for p in inputs}:
        raise ProjectError("run input set/hashes differ from the current source-linked plan")

    tasks = {task["id"]: task for task in source["tasks"]}
    if set(report.get("tasks", {})) != set(tasks):
        raise ProjectError("run task set differs from plan")
    for name, task in report["tasks"].items():
        if task.get("kind") != tasks[name]["kind"] or task.get("status") not in ("pass", "fail", "pending"):
            raise ProjectError("run task metadata differs from plan or has unknown status")
    _verify_services(plan, root, source, report, tasks)
    _verify_requirements(plan, source, report)
    return source, report, verify(root)


def _verify_services(plan, root, source, report, tasks):
    kinds={task['kind'] for task in source['tasks']}
    # These verifiers examine only their corresponding task kind. Import them
    # only when that kind exists, preserving every check for relevant projects.
    if 'module_water_rules' in kinds:
        from .module_water_rules import verify_workflow
        verify_workflow(source['tasks'],root,plan.parent,report['tasks'])
    if 'module_electrical_rules' in kinds:
        from .module_electrical_rules import verify_workflow as verify_electrical_workflow
        verify_electrical_workflow(source['tasks'],root,plan.parent,report['tasks'])
    if 'module_electrical_native' in kinds:
        from .module_electrical_native import verify_workflow as verify_electrical_native_workflow
        verify_electrical_native_workflow(source['tasks'],root,report['tasks'])
    if 'spatial_terminal_stubs' in kinds:
        from .spatial_terminal_stubs import verify_workflow as verify_terminal_stub_workflow
        verify_terminal_stub_workflow(source['tasks'],root,plan.parent,report['tasks'])
    if 'spatial_terminal_inlets' in kinds:
        from .spatial_terminal_inlets import verify_workflow as verify_terminal_inlet_workflow
        verify_terminal_inlet_workflow(source['tasks'],root,plan.parent,report['tasks'])
    if 'spatial_terminal_ifc' in kinds:
        from .spatial_terminal_ifc import verify_workflow as verify_terminal_ifc_workflow
        verify_terminal_ifc_workflow(source['tasks'],root,plan.parent,report['tasks'])
    if 'spatial_terminal_coordination' in kinds:
        from .spatial_terminal_coordination import verify_workflow as verify_terminal_coordination_workflow
        verify_terminal_coordination_workflow(source['tasks'],root,plan.parent,report['tasks'])
    if 'spatial_terminal_native' in kinds:
        from .spatial_terminal_native import verify_workflow as verify_spatial_native_workflow
        verify_spatial_native_workflow(source['tasks'],root,plan.parent,report['tasks'])
    if 'spatial_terminal_drawing' in kinds:
        from .spatial_terminal_drawing import verify_workflow as verify_terminal_drawing_workflow
        verify_terminal_drawing_workflow(source['tasks'],root,plan.parent,report['tasks'])
    if 'spatial_terminal_performance' in kinds:
        from .spatial_terminal_performance import verify_workflow as verify_terminal_performance_workflow
        verify_terminal_performance_workflow(source['tasks'],root,plan.parent,report['tasks'])
    if 'spatial_air_allocation' in kinds:
        from .spatial_air_allocation import verify_workflow as verify_air_allocation_workflow
        verify_air_allocation_workflow(source['tasks'],root,plan.parent,report['tasks'])
    if 'spatial_air_balance' in kinds:
        from .spatial_air_balance import verify_workflow as verify_air_balance_workflow
        verify_air_balance_workflow(source['tasks'],root,plan.parent,report['tasks'])
    for name,task in tasks.items():
        if task['kind']=='rectangular_fan_operating_point' and task.get('depends_on') in tasks and tasks[task['depends_on']]['kind']=='module_analysis':
            if (root/name/'fan.json').is_file() or report['tasks'][name]['status']=='pass':
                from .module_fan import verify as verify_module_fan
                fan=verify_module_fan(root/name)
                if report['tasks'][name]['status']!=('pass' if fan['calculated_checks_pass'] else 'fail'):raise ProjectError('Workflow fan status contradicts retained/replayed result')


def _verify_requirements(plan, source, report):
    recorded=report.get('requirements',[])
    if not isinstance(recorded,list) or len(recorded)!=len(source['requirements']):raise ProjectError('run requirement coverage differs from plan')
    by_id={r['id']:r for r in recorded}
    if len(by_id)!=len(recorded) or set(by_id)!={r['id'] for r in source['requirements']}:raise ProjectError('run requirement identities differ from plan')
    artifacts=report.get('artifact_hashes')
    if not isinstance(artifacts,dict):raise ProjectError('recorded artifact hashes required')
    source_rows={r['id']:r for r in plan_documents(plan.parent,source)['passages']}
    for requirement in source['requirements']:
        row=by_id[requirement['id']]
        if any(row.get(key)!=value for key,value in requirement.items()):raise ProjectError('run requirement text/task differs from source plan')
        if row.get('execution_status')!=report['tasks'][requirement['task']]['status']:raise ProjectError('run execution matrix contradicts task status')
        locator=json.loads(json.dumps({k:v for k,v in source_rows[requirement['passage']].items() if k not in ('id','text')}))
        if row.get('source_locator')!=locator:raise ProjectError('run source locator differs from current brief passage')
        if row.get('supporting_evidence',{})!=requirement_support(requirement,report['tasks'],artifacts):
            raise ProjectError('run supporting evidence differs from declared tasks')
        expected={name for name in artifacts if name.startswith(requirement['task']+'/')}
        if set(row.get('evidence',[]))!=expected:raise ProjectError('run requirement artifact inventory differs from task evidence')
