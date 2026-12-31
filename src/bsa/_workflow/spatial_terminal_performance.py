"""Query pinned terminal catalogues using exact inherited maximum/minimum flows."""
import argparse
import importlib.metadata
import json
from pathlib import Path
from .source_refs import file_hash as digest
from .module_contract import read_json
from . import spatial_air_allocation, terminal_catalogue, terminal_operating_points
from .terminal_operating_points import prepare
from .workspace import allowed


def selections(path):
    path=Path(path).resolve();before=digest(path);data=read_json(path);pins={str(path):before};selected={}
    if not isinstance(data,dict) or not data:raise ValueError('Nonempty exact terminal selection mapping required')
    for terminal,row in data.items():
        if not isinstance(row,dict) or set(row)!={'settings','source','classification'} or not isinstance(row['source'],str) or not row['source'].strip() or row['classification'] not in ('given','measured','assumed','secondary_transcription','design_choice'):
            raise ValueError('Explicit source-classified terminal product selections required;replacement flows forbidden')
        relative=row['settings']
        if not isinstance(relative,str) or not relative.strip() or Path(relative).is_absolute():raise ValueError('Relative catalogue settings path required')
        setting=(path.parent/relative).resolve()
        if not allowed(setting):raise ValueError('Product settings outside selected source workspace')
        spec,source_pins=terminal_catalogue.settings_inputs(setting);pins.update(source_pins)
        catalogue=read_json(setting.parent/spec['catalogue'])
        if catalogue.get('source_sha256')!=spec['source_sha256'] or not isinstance(catalogue.get('model'),str) or not catalogue['model'].strip() or not isinstance(catalogue.get('locator'),str) or not catalogue['locator'].strip() or type(catalogue.get('damper')) is not bool:
            raise ValueError('Source-bound product model,locator and explicit damper state required')
        if not isinstance(catalogue.get('rows'),list) or len(catalogue['rows'])<2:raise ValueError('At least two source performance rows required')
        terminal_catalogue.calculate(catalogue['rows'],catalogue['rows'][0]['flow_L_s'])
        selected[terminal]=dict(selection=row,settings=spec,catalogue=catalogue)
    return selected,pins


def method_pins():
    if importlib.metadata.version('fluids')!='1.3.1':raise ValueError('Pinned fluids1.3.1 required')
    paths = terminal_catalogue.method_paths()
    for source in (__file__, spatial_air_allocation.__file__, terminal_operating_points.__file__, terminal_catalogue.interp.__code__.co_filename):
        paths.add(Path(source).resolve())
    return {str(path): digest(path) for path in sorted(paths)}


def run(allocation,basis,out):
    allocation,basis,out=[Path(p).resolve() for p in (allocation,basis,out)]
    if not all(allowed(p) for p in (allocation,basis,out)) or out.exists() or allocation.name!='terminal-allocation.json':raise ValueError('Verified allocation,selected source workspace and new output required')
    before=digest(allocation);record=spatial_air_allocation.verify(allocation.parent);selected,pins=selections(basis)
    pins.update(record['inputs']);pins[str(allocation)]=before;pins.update(method_pins())
    if any(out==Path(p) or out in Path(p).parents for p in pins):raise ValueError('Performance output must be separate from sources')
    calculation=prepare(record,selected);spatial_air_allocation.verify(allocation.parent)
    if any(digest(Path(p))!=sha for p,sha in pins.items()):raise ValueError('Performance source or method changed')
    result=dict(allocation_result=str(allocation),basis=str(basis),inputs=pins,calculation=calculation,design_accepted=False)
    out.mkdir(parents=True);(out/'terminal-performance.json').write_text(json.dumps(result,indent=2),encoding='utf-8');return result


def verify(folder):
    folder=Path(folder).resolve()
    if not allowed(folder):raise ValueError('Selected performance workspace required')
    result=read_json(folder/'terminal-performance.json')
    if set(result)!={'allocation_result','basis','inputs','calculation','design_accepted'} or result['design_accepted'] is not False:raise ValueError('Exact scoped performance report required')
    source=Path(result['allocation_result']);basis=Path(result['basis'])
    if not allowed(source) or not allowed(basis) or source.name!='terminal-allocation.json':raise ValueError('Selected verified terminal source required')
    before=digest(source);record=spatial_air_allocation.verify(source.parent);selected,pins=selections(basis)
    pins.update(record['inputs']);pins[str(source)]=before;pins.update(method_pins())
    if pins!=result['inputs'] or any(digest(Path(p))!=sha for p,sha in pins.items()):raise ValueError('Performance source/method pins differ')
    if prepare(record,selected)!=result['calculation']:raise ValueError('Terminal performance differs from source replay')
    return result


def verify_workflow(tasks,root,plan_root,record):
    for task in tasks:
        if task['kind']!='spatial_terminal_performance':continue
        folder=Path(root)/task['id']
        if not (folder/'terminal-performance.json').is_file():
            if record[task['id']]['status']=='pass':raise ValueError('Passing terminal performance lacks report')
            continue
        report=verify(folder);expected='pass' if report['calculation']['status']=='calculated' else 'pending'
        if Path(report['allocation_result'])!=(Path(root)/task['depends_on']/'terminal-allocation.json').resolve() or Path(report['basis'])!=(Path(plan_root)/task['basis']).resolve():raise ValueError('Performance replaced declared allocation/basis')
        if record[task['id']]['status']!=expected or record[task['depends_on']]['status']!='pass':raise ValueError('Performance execution dependency differs')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('allocation');parser.add_argument('--basis',required=True);parser.add_argument('--out',required=True)
    args=parser.parse_args();run(args.allocation,args.basis,args.out)
