"""Bind declared terminal choices to verified per-space thermal/air balances."""
import argparse
import json
from pathlib import Path
from .source_refs import file_hash as digest
from .module_contract import read_json
from .spatial_results import verify_result
from . import air_allocation, room_terminal_allocation, service_areas, spatial_air_balance
from .room_terminal_allocation import prepare
from .workspace import allowed


def method_paths():
    modules = (room_terminal_allocation, air_allocation, service_areas)
    return (Path(__file__).resolve(), *(Path(m.__file__).resolve() for m in modules), *spatial_air_balance.method_paths())


def _pins(balance, basis, report):
    return report['inputs'] | {str(path): digest(path) for path in (balance, basis, *method_paths())}


def run(balance,basis,out):
    balance,basis,out=[Path(p).resolve() for p in (balance,basis,out)]
    if not all(allowed(p) for p in (balance,basis,out)) or out.exists():raise ValueError('Selected workspace and new terminal allocation output required')
    report=spatial_air_balance.verify(balance.parent)
    if balance.name!='air-balance.json':raise ValueError('Exact verified spatial air balance report required')
    producer = verify_result(report['producer_result'])
    pins = _pins(balance, basis, report)
    if any(out==Path(p) or out in Path(p).parents for p in pins):raise ValueError('Terminal allocation output must be separate from sources')
    calculation=prepare(report,producer,read_json(basis));spatial_air_balance.verify(balance.parent)
    if any(digest(Path(p))!=sha for p,sha in pins.items()):raise ValueError('Terminal allocation source/method changed')
    result=dict(balance_result=str(balance),basis=str(basis),inputs=pins,calculation=calculation,design_accepted=False)
    out.mkdir(parents=True);(out/'terminal-allocation.json').write_text(json.dumps(result,indent=2),encoding='utf-8');return result


def verify(folder):
    folder=Path(folder).resolve()
    if not allowed(folder):raise ValueError('Selected terminal allocation workspace required')
    result=read_json(folder/'terminal-allocation.json')
    if set(result)!={'balance_result','basis','inputs','calculation','design_accepted'} or result['design_accepted'] is not False:raise ValueError('Exact scoped terminal allocation report required')
    balance=Path(result['balance_result']);basis=Path(result['basis'])
    if not allowed(balance) or not allowed(basis) or balance.name!='air-balance.json':raise ValueError('Selected verified balance/basis sources required')
    report=spatial_air_balance.verify(balance.parent);producer=verify_result(report['producer_result'])
    pins = _pins(balance, basis, report)
    if pins!=result['inputs'] or any(digest(Path(p))!=sha for p,sha in pins.items()):raise ValueError('Terminal allocation source/method pins differ')
    if result['calculation']!=json.loads(json.dumps(prepare(report,producer,read_json(basis)))):raise ValueError('Terminal allocation differs from source replay')
    return result


def verify_workflow(tasks,root,plan_root,record):
    for task in tasks:
        if task['kind']!='spatial_air_allocation':continue
        folder=Path(root)/task['id']
        if not (folder/'terminal-allocation.json').is_file():
            if record[task['id']]['status']=='pass':raise ValueError('Passing terminal allocation lacks its report')
            continue
        report=verify(folder)
        if Path(report['balance_result'])!=(Path(root)/task['depends_on']/'air-balance.json').resolve() or Path(report['basis'])!=(Path(plan_root)/task['basis']).resolve():raise ValueError('Terminal allocation replaced declared balance/basis')
        if record[task['id']]['status']!='pass' or record[task['depends_on']]['status']!='pass':raise ValueError('Terminal allocation dependency status differs')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('balance');parser.add_argument('--basis',required=True);parser.add_argument('--out',required=True)
    args=parser.parse_args();run(args.balance,args.basis,args.out)
