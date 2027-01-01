"""Bind verified common native water results to existing jurisdiction pipe rules."""
import argparse
import json
import os
from pathlib import Path

from .source_refs import file_hash as digest
from .module_contract import read_json
from .workspace import ROOT
from .workflow_modules import run_rule_provider as run_module, verify_result
from . import water_rule_evidence as evidence
from .water_rule_evidence import paths as paths


def binding(producer, basis, pack, sources):
    return evidence.binding(producer, basis, pack, sources, verify_producer=verify_result)


def run(producer, basis, pack, sources, out):
    return evidence.run(producer, basis, pack, sources, out, verify_producer=verify_result)


def verify(folder):
    folder = Path(folder).resolve()
    if (folder / "provider/result.json").is_file():
        return registered_report(folder)
    return evidence.verify(folder, verify_producer=verify_result)


def run_registered(producer,basis,pack,sources,out,*,disabled=False):
    """Materialize the same verified producer into the trusted rule boundary."""
    producer,basis,pack,sources,out=[Path(p).resolve() for p in (producer,basis,pack,sources,out)]
    upstream=verify_result(producer)
    if out.exists():raise ValueError('New registered rule task output required')
    out.mkdir(parents=True)
    request=dict(schema='bsa.module-request/1',project_id=upstream['project_id'],scenario_id=upstream['scenario_id'],
        capability='regulation.water.saved-native',coordinate_frame=upstream['payload']['coordinate_frame'],
        sources={k:dict(path=os.path.relpath(p,out),sha256=digest(p)) for k,p in [('producer',producer),('basis',basis),('pack',pack)]})
    path=out/'request.json';path.write_text(json.dumps(request,indent=2),encoding='utf-8')
    run_module(path,'bsa.hvac-water-rules',out/'provider',runtime=dict(sources=sources),disabled=disabled)
    return registered_report(out)


def registered_report(folder):
    result=verify_result(Path(folder)/'provider/result.json')
    if result['provider']['id']!='bsa.hvac-water-rules':raise ValueError('Unexpected registered water rule provider')
    if result['execution']['status']=='completed':return verify(Path(folder)/'provider/rules')
    request_path=Path(result['request']['path']);request=read_json(request_path)
    sources={k:str((request_path.parent/r['path']).resolve()) for k,r in request['sources'].items()}
    return dict(producer_result=sources['producer'],basis=sources['basis'],pack=sources['pack'],
        status='fail' if result['execution']['status']=='failed' else 'pending',inputs=result['inputs'],
        scope='Registered water rule provider '+result['execution']['status']+';no engineering assessment produced')


def validate_gates(tasks):
    """Prevent known water/drawing consumers from borrowing another model's check."""
    known={t['id']:t for t in tasks};ancestors={}
    for task in tasks:
        parents=set(task.get('requires_pass',[]))|({task['depends_on']} if task.get('depends_on') else set())
        upstream=set(parents)
        for parent in parents:upstream.update(ancestors.get(parent,set()))
        ancestors[task['id']]=upstream
        for name in upstream:
            rule=known[name]
            if rule['kind']!='module_water_rules':continue
            producer=known[rule['depends_on']];model=producer.get('depends_on')
            if task['kind'] in ('ifc_views','ifc_views_native'):
                view=known.get(task.get('depends_on'),{}) if task['kind']=='ifc_views_native' else task
                if view.get('kind')!='ifc_views' or model is None or view.get('depends_on')!=model:raise ValueError('Water rule drawing gate requires the same native authoring producer')
            elif task['kind'] in ('water_network','water_coordination','circulation_duty','epanet_pipe_regulations','regulated_water_model','water_pipe_regulations','module_analysis','module_authoring','ifc_drawing','ifc_native'):
                raise ValueError('Water rule gate has no supported same-producer handoff for this consumer;replacement inputs forbidden')


def verify_workflow(tasks,root,plan_root,report_tasks):
    from .workflow_modules import result_path,selected_rule_provider
    known={t['id']:t for t in tasks}
    for task in tasks:
        if task['kind']!='module_water_rules':continue
        folder=Path(root)/task['id'];path=folder/'module-water-rules.json';registered=folder/'provider/result.json'
        if not path.is_file() and not registered.is_file() and report_tasks[task['id']]['status']!='pass':continue
        selection=read_json(Path(root)/'workflow.json')['module_selection']
        selected=selected_rule_provider(task,selection)
        if registered.is_file()!=bool(selected):raise ValueError('Water rule provider differs from declared task/host selection')
        report=verify(folder);expected=result_path(root,known[task['depends_on']]).resolve()
        if registered.is_file():
            result=verify_result(registered)
            if result['provider']['id']!=selected:raise ValueError('Water rule provider differs from host selection')
            disabled=selected in selection['disabled_providers']
            if disabled!=any(d['code']=='provider_disabled' for d in result['execution']['diagnostics']):raise ValueError('Water rule disable state differs from host selection')
        keys=('basis','pack','sources') if 'sources' in report else ('basis','pack')
        if Path(report['producer_result']).resolve()!=expected or any(Path(report[k]).resolve()!=(Path(plan_root)/task[k]).resolve() for k in keys):raise ValueError('Workflow water rule inputs differ from declared producer/basis/pack/sources')
        if report_tasks[task['id']]['status']!=report['status']:raise ValueError('Workflow water rule status contradicts retained result')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('producer')
    for key in ('basis','pack','sources','out'):p.add_argument('--'+key,required=True)
    args=p.parse_args();result=run(args.producer,args.basis,args.pack,args.sources,args.out);verify(args.out)
    print(result['status']+';full compliance not established');raise SystemExit(0 if result['status']=='pass' else 2)
