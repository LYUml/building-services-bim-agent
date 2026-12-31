"""Editable source-bound room outlines and terminal centre/airflow schematic."""
import argparse
import json
from pathlib import Path
from . import terminal_airflow_dxf as dxf
from .terminal_airflow_dxf import expected as expected, inspect as inspect
from .source_refs import file_hash as digest
from .module_contract import read_json
from .workspace import allowed
from . import spatial_air_allocation as allocation
from . import spatial_air_balance as balance
from .spatial_results import verify_result


SCOPE = 'World XY source room boundaries and terminal centre/airflow schematic only;centres have no physical size or mounting elevation. No duct routing,installation or native DWG acceptance'


def _source(path, settings):
    report=allocation.verify(path.parent)
    if path.name!='terminal-allocation.json':raise ValueError('Exact verified allocation report required')
    upstream=balance.verify(Path(report['balance_result']).parent);producer=verify_result(upstream['producer_result'])
    dxf.check_runtime()
    pins=dict(report['inputs']);pins[str(path)]=digest(path);pins[str(settings)]=digest(settings);pins[str(Path(__file__).resolve())]=digest(Path(__file__))
    method = Path(dxf.__file__).resolve()
    pins[str(method)] = digest(method)
    specification = read_json(settings)
    rows, bindings = dxf.layout(report, producer, specification)
    return rows, pins, bindings, specification['annotation_height_m']


def source(path, settings):
    return _source(path, settings)[:2]


def run(path,settings,out):
    path,settings,out=[Path(p).resolve() for p in (path,settings,out)]
    if not all(allowed(p) for p in (path,settings,out)) or out.exists():raise ValueError('Selected source workspace and new output required')
    rows, pins, bindings, height = _source(path, settings)
    if any(out==Path(p) or out in Path(p).parents for p in pins):raise ValueError('Drawing output overlaps sources')
    out.mkdir(parents=True)
    drawing = out / 'Terminal Airflow Schematic.dxf'
    dxf.save(drawing, rows, height)
    if dxf.read(drawing, height) != rows:
        raise ValueError('Saved drawing differs from inherited geometry/flows')
    allocation.verify(path.parent)
    if any(digest(Path(p))!=sha for p,sha in pins.items()):raise ValueError('Drawing source changed')
    result=dict(id_bindings=bindings,allocation=str(path),settings=str(settings),inputs=pins,dxf_sha256=digest(drawing),entity_count=len(rows),saved_dxf_correspondence=True,native_reopen_pass=False,plot_visual_review='pending',design_accepted=False,
        scope=SCOPE)
    (out/'drawing.json').write_text(json.dumps(result,indent=2),encoding='utf-8');verify(out);return result


def verify(folder):
    folder=Path(folder).resolve()
    if not allowed(folder):raise ValueError('Selected drawing workspace required')
    r=read_json(folder/'drawing.json')
    if set(r)!={'id_bindings','allocation','settings','inputs','dxf_sha256','entity_count','saved_dxf_correspondence','native_reopen_pass','plot_visual_review','design_accepted','scope'}:raise ValueError('Exact scoped drawing report required')
    path=Path(r['allocation']);settings=Path(r['settings'])
    if not all(allowed(p) for p in (path,settings)) or r.get('design_accepted') is not False or r.get('native_reopen_pass') is not False:raise ValueError('Scoped unaccepted drawing and selected sources required')
    rows, pins, bindings, height = _source(path, settings)
    if r.get('id_bindings')!=bindings:raise ValueError('Drawing source identity bindings differ')
    drawing=folder/'Terminal Airflow Schematic.dxf'
    if r['inputs']!=pins or any(digest(Path(p))!=sha for p,sha in pins.items()) or r['dxf_sha256']!=digest(drawing):raise ValueError('Drawing source/output pins differ')
    if r['scope'] != SCOPE or dxf.read(drawing, height)!=rows or r['entity_count']!=len(rows) or r['saved_dxf_correspondence'] is not True or r['plot_visual_review']!='pending':raise ValueError('Saved drawing differs from source replay')
    return r


def verify_workflow(tasks,root,plan_root,record):
    for task in tasks:
        if task['kind']!='spatial_terminal_drawing':continue
        folder=Path(root)/task['id']
        if not (folder/'drawing.json').is_file():
            if record[task['id']]['status']=='pass':raise ValueError('Passing spatial drawing lacks report')
            continue
        report=verify(folder)
        if Path(report['allocation'])!=(Path(root)/task['depends_on']/'terminal-allocation.json').resolve() or Path(report['settings'])!=(Path(plan_root)/task['settings']).resolve():raise ValueError('Spatial drawing replaced declared source/settings')
        if record[task['id']]['status']!='pass' or record[task['depends_on']]['status']!='pass':raise ValueError('Spatial drawing execution dependency differs')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('allocation');parser.add_argument('--settings',required=True);parser.add_argument('--out',required=True)
    args=parser.parse_args();run(args.allocation,args.settings,args.out)
