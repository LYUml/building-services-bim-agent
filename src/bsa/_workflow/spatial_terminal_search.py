"""Bounded automatic terminal candidate search using existing allocation/catalogue engines."""
import argparse
import json
import os
from pathlib import Path
from .source_refs import file_hash as digest
from .module_contract import read_json
from .spatial_results import verify_result
from .workspace import allowed
from . import spatial_terminal_performance as performance
from . import spatial_air_allocation as allocation
from . import spatial_terminal_revision as revision, terminal_grid_search
from .terminal_grid_search import prepare


def source(original,policy):
    if original.name!='terminal-performance.json' or not allowed(original) or not allowed(policy):raise ValueError('Exact selected original performance and policy required')
    before=performance.verify(original.parent);old=allocation.verify(Path(before['allocation_result']).parent)
    from . import spatial_air_balance
    balance=spatial_air_balance.verify(Path(old['balance_result']).parent);producer=verify_result(balance['producer_result'])
    selected,pins=performance.selections(Path(before['basis']));pins.update(before['inputs']);pins[str(original)]=digest(original);pins[str(policy)]=digest(policy);pins[str(Path(__file__).resolve())]=digest(Path(__file__))
    method = Path(terminal_grid_search.__file__).resolve()
    pins[str(method)] = digest(method)
    return before,old,balance,producer,selected,pins


def product_basis(before,selected,proposal,out):
    products={}
    for terminal,ancestor in proposal['product_inheritance'].items():
        row=selected[ancestor]['selection'];setting=(Path(before['basis']).parent/row['settings']).resolve()
        products[terminal]=dict(row,settings=os.path.relpath(setting,out))
    return products


def run(original,policy,out,drawing_settings=None):
    original,policy,out=[Path(p).resolve() for p in (original,policy,out)]
    if not all(allowed(p) for p in (original,policy,out)) or original.name!='terminal-performance.json' or out.exists():raise ValueError('Verified original sources and fresh selected search output required')
    before,old,balance,producer,selected,pins=source(original,policy);proposal=prepare(balance,producer,old,selected,read_json(policy))
    if any(out==Path(p) or out in Path(p).parents for p in pins):raise ValueError('Search output overlaps source')
    if drawing_settings is not None:
        drawing_settings=Path(drawing_settings).resolve()
        if not allowed(drawing_settings):raise ValueError('Selected drawing settings required')
        pins[str(drawing_settings)]=digest(drawing_settings)
    out.mkdir(parents=True)
    if proposal['status']=='candidate_available':
        basis=out/'terminal-basis.json';basis.write_text(json.dumps(proposal['basis'],indent=2),encoding='utf-8')
        path=out/'products.json';path.write_text(json.dumps(product_basis(before,selected,proposal,out),indent=2),encoding='utf-8')
        revision.run(original,basis,path,out/'candidate')
        if drawing_settings is not None:
            from . import spatial_terminal_drawing
            spatial_terminal_drawing.run(out/'candidate/allocation/terminal-allocation.json',drawing_settings,out/'drawing')
    if any(digest(Path(p))!=sha for p,sha in pins.items()):raise ValueError('Search source changed')
    result=dict(original=str(original),policy=str(policy),inputs=pins,proposal=proposal,drawing_settings=str(drawing_settings) if drawing_settings else None,design_accepted=False)
    result['artifacts']={p.relative_to(out).as_posix():digest(p) for p in out.rglob('*') if p.is_file()}
    (out/'search.json').write_text(json.dumps(result,indent=2),encoding='utf-8');return result


def verify(folder):
    folder=Path(folder).resolve()
    if not allowed(folder):raise ValueError('Selected search workspace required')
    result=read_json(folder/'search.json');original=Path(result['original']);policy=Path(result['policy'])
    if not allowed(original) or not allowed(policy):raise ValueError('Selected search sources required')
    before,old,balance,producer,selected,pins=source(original,policy)
    if result['drawing_settings'] is not None:
        if not allowed(Path(result['drawing_settings'])):raise ValueError('Selected drawing settings required')
        pins[result['drawing_settings']]=digest(Path(result['drawing_settings']))
    expected=prepare(balance,producer,old,selected,read_json(policy));artifacts={p.relative_to(folder).as_posix():digest(p) for p in folder.rglob('*') if p.is_file() and p!=folder/'search.json'}
    if set(result)!={'original','policy','inputs','proposal','drawing_settings','design_accepted','artifacts'} or result['design_accepted'] is not False or result['proposal']!=expected or result['inputs']!=pins or result['artifacts']!=artifacts or any(digest(Path(p))!=sha for p,sha in pins.items()):raise ValueError('Search source/proposal/artifact replay differs')
    if expected['status']=='candidate_available':
        candidate=revision.verify(folder/'candidate')
        if candidate['original']!=str(original) or candidate['basis']!=str(folder/'terminal-basis.json') or candidate['products']!=str(folder/'products.json'):raise ValueError('Search candidate replaced source bindings')
        if read_json(folder/'products.json')!=product_basis(before,selected,expected,folder):raise ValueError('Search replaced inherited product selection')
        if read_json(folder/'terminal-basis.json')!=expected['basis']:raise ValueError('Search replaced proposed terminal basis')
        if result['drawing_settings'] is not None:
            from . import spatial_terminal_drawing
            drawing=spatial_terminal_drawing.verify(folder/'drawing')
            if drawing['allocation']!=str(folder/'candidate/allocation/terminal-allocation.json') or drawing['settings']!=result['drawing_settings']:raise ValueError('Search drawing replaced selected allocation/settings')
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('original');parser.add_argument('--policy',required=True);parser.add_argument('--out',required=True);parser.add_argument('--drawing-settings');a=parser.parse_args();r=run(a.original,a.policy,a.out,a.drawing_settings);print(r['proposal']['status'],'design acceptance pending')
