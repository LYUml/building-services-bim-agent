"""Bind a verified electrical module and explicit radial topology to existing rules."""
import argparse
import json
import os
from pathlib import Path

from .source_refs import file_hash as digest
from .module_contract import read_json
from .workspace import ROOT
from .module_runtime import SavedResult
from .workflow_modules import get_provider, run_rule_provider as run_module, verify_result
from . import electrical_rule_evidence as evidence
from .electrical_rule_evidence import METRIC as METRIC, paths as paths


def verified_schematic(rule):
    """Audit the same verified producer that supplied the rule calculation."""
    producer = Path(rule['producer_result'])
    circuits = get_provider('bsa.single-phase-circuits')
    module = SavedResult(producer).verify(circuits)
    source=(producer.parent/module['payload']['schematic_dxf']['path']).resolve()
    request_path=Path(module['request']['path']);request=read_json(request_path)
    project=read_json((request_path.parent/request['sources']['project']['path']).resolve())
    audit=circuits.verify_schematic(project,source)
    return producer,source,audit


def binding(producer, topology, basis, pack, sources):
    return evidence.binding(producer, topology, basis, pack, sources, verify_producer=verify_result)


def run(producer, topology, basis, pack, sources, out):
    return evidence.run(producer, topology, basis, pack, sources, out, verify_producer=verify_result)


def verify(folder):
    folder = Path(folder).resolve()
    if (folder / "provider/result.json").is_file():
        return registered_report(folder)
    return evidence.verify(folder, verify_producer=verify_result)


def run_registered(producer,topology,basis,pack,sources,out,*,disabled=False):
    """Materialize the same verified producer into the trusted rule boundary."""
    producer,topology,basis,pack,sources,out=[Path(p).resolve() for p in (producer,topology,basis,pack,sources,out)]
    upstream=verify_result(producer)
    if not out.is_relative_to(ROOT) or out.exists():raise ValueError('New repository-local registered rule task output required')
    out.mkdir(parents=True)
    request=dict(schema='bsa.module-request/1',project_id=upstream['project_id'],scenario_id=upstream['scenario_id'],
        capability='regulation.electrical.radial-paths',coordinate_frame=upstream['payload']['coordinate_frame'],
        sources={k:dict(path=os.path.relpath(p,out),sha256=digest(p)) for k,p in [('producer',producer),('topology',topology),('basis',basis),('pack',pack)]})
    path=out/'request.json';path.write_text(json.dumps(request,indent=2),encoding='utf-8')
    run_module(path,'bsa.electrical-path-rules',out/'provider',runtime=dict(sources=sources),disabled=disabled)
    return registered_report(out)


def registered_report(folder):
    result=verify_result(Path(folder)/'provider/result.json')
    if result['provider']['id']!='bsa.electrical-path-rules':raise ValueError('Unexpected registered electrical rule provider')
    if result['execution']['status']=='completed':return verify(Path(folder)/'provider/rules')
    request_path=Path(result['request']['path']);request=read_json(request_path)
    sources={k:str((request_path.parent/r['path']).resolve()) for k,r in request['sources'].items()}
    return dict(producer_result=sources['producer'],topology=sources['topology'],basis=sources['basis'],pack=sources['pack'],
        status='fail' if result['execution']['status']=='failed' else 'pending',inputs=result['inputs'],
        scope='Registered electrical rule provider '+result['execution']['status']+';no engineering assessment produced')


def verify_workflow(tasks,root,plan_root,report_tasks,selection=None):
    from .workflow_modules import result_path,selected_rule_provider
    known={t['id']:t for t in tasks}
    for task in tasks:
        if task['kind']!='module_electrical_rules':continue
        folder=Path(root)/task['id'];path=folder/'electrical-module-rules.json';registered=folder/'provider/result.json'
        if not path.is_file() and not registered.is_file() and report_tasks[task['id']]['status']!='pass':continue
        host_selection=selection if selection is not None else read_json(Path(root)/'workflow.json')['module_selection']
        selected=selected_rule_provider(task,host_selection)
        if registered.is_file()!=bool(selected):raise ValueError('Electrical rule provider differs from declared task/host selection')
        report=verify(folder);expected=result_path(root,known[task['depends_on']]).resolve()
        if registered.is_file():
            result=verify_result(registered)
            if result['provider']['id']!=selected:raise ValueError('Electrical rule provider differs from host selection')
            disabled=selected in host_selection['disabled_providers']
            if disabled!=any(d['code']=='provider_disabled' for d in result['execution']['diagnostics']):raise ValueError('Electrical rule disable state differs from host selection')
        keys=('topology','basis','pack','sources') if 'sources' in report else ('topology','basis','pack')
        if Path(report['producer_result']).resolve()!=expected or any(Path(report[k]).resolve()!=(Path(plan_root)/task[k]).resolve() for k in keys):raise ValueError('Workflow electrical rules differ from declared producer/topology/basis/pack/sources')
        if report['status']!=report_tasks[task['id']]['status']:raise ValueError('Workflow electrical rule status contradicts retained result')


def validate_gates(tasks):
    known={t['id']:t for t in tasks};ancestors={}
    for task in tasks:
        parents=set(task.get('requires_pass',[]))|({task['depends_on']} if task.get('depends_on') else set())
        upstream=set(parents)
        for parent in parents:upstream.update(ancestors.get(parent,set()))
        ancestors[task['id']]=upstream
        if any(known[name]['kind']=='module_electrical_rules' for name in upstream) and task['kind'] in ('electrical','electrical_fault','electrical_regulations','electrical_lighting','electrical_coordination','native_cad','base_overlay','module_analysis','module_authoring','bim','ifc_views','ifc_views_native','ifc_drawing','ifc_native'):
            raise ValueError('Electrical rule gate has no supported same-producer handoff for this consumer;replacement inputs forbidden')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('producer')
    for key in ('topology','basis','pack','sources','out'):p.add_argument('--'+key,required=True)
    a=p.parse_args();r=run(a.producer,a.topology,a.basis,a.pack,a.sources,a.out);verify(a.out);print(r['status']+';full compliance not established');raise SystemExit(0 if r['status']=='pass' else 2)
