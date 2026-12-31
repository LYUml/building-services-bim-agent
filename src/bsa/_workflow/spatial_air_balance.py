"""Inherit neutral space areas into the existing classified thermal/air balance."""
import argparse
import json
from pathlib import Path
from .source_refs import file_hash as digest
from .module_contract import read_json
from .spatial_results import verify_result
from . import air_load, spatial_room_balance
from .spatial_room_balance import prepare
from .workspace import allowed


def method_paths():
    return tuple(Path(name).resolve() for name in (__file__, spatial_room_balance.__file__, air_load.__file__))


def _pins(producer, basis, result):
    return {str(path): digest(path) for path in (producer, basis, *method_paths())} | result['inputs']


def run(producer,basis,out):
    producer,basis,out=[Path(p).resolve() for p in (producer,basis,out)]
    if not all(allowed(p) for p in (producer,basis,out)) or out.exists():raise ValueError('Selected workspace and new air balance output required')
    result=verify_result(producer)
    pins = _pins(producer, basis, result)
    if any(out==Path(p) or out in Path(p).parents for p in pins):raise ValueError('Air balance output must be separate from sources')
    calculation=prepare(result,read_json(basis));verify_result(producer)
    if any(digest(Path(p))!=sha for p,sha in pins.items()):raise ValueError('Air balance source or method changed')
    report=dict(producer_result=str(producer),basis=str(basis),inputs=pins,calculation=calculation,design_accepted=False)
    out.mkdir(parents=True);(out/'air-balance.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report


def verify(folder):
    if not allowed(folder):raise ValueError('Spatial air balance requires selected workspace')
    report=read_json(Path(folder)/'air-balance.json')
    if set(report)!={'producer_result','basis','inputs','calculation','design_accepted'} or report['design_accepted'] is not False:raise ValueError('Exact scoped spatial air balance report required')
    if not allowed(report['producer_result']) or not allowed(report['basis']):raise ValueError('Spatial air balance sources require selected workspace')
    if any(digest(Path(p))!=sha for p,sha in report['inputs'].items()):raise ValueError('Spatial air balance inputs changed')
    result=verify_result(report['producer_result'])
    expected = _pins(Path(report['producer_result']), Path(report['basis']), result)
    if expected!=report['inputs']:raise ValueError('Complete spatial air balance source/method pins required')
    if report['calculation']!=prepare(result,read_json(report['basis'])):raise ValueError('Spatial air balance differs from source replay')
    return report


def verify_workflow(tasks,run_root,plan_root,record):
    from .workflow_artifacts import result_path
    for task in tasks:
        if task['kind']!='spatial_air_balance':continue
        folder=Path(run_root)/task['id']
        if not (folder/'air-balance.json').is_file():
            if record[task['id']]['status']=='pass':raise ValueError('Passing spatial air balance lacks its report')
            continue
        report=verify(folder);parent=next(t for t in tasks if t['id']==task['depends_on'])
        if Path(report['producer_result'])!=result_path(run_root,parent).resolve() or Path(report['basis'])!=(Path(plan_root)/task['basis']).resolve():raise ValueError('Spatial air balance replaced its declared producer/basis')
        if record[task['id']]['status']!='pass' or record[parent['id']]['status']!='pass':raise ValueError('Spatial air balance execution dependency differs')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('producer');parser.add_argument('--basis',required=True);parser.add_argument('--out',required=True)
    args=parser.parse_args();run(args.producer,args.basis,args.out)
