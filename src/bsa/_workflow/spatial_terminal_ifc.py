"""Add source-classified terminal envelopes to an inherited IFC without replacing rooms."""
import argparse
import importlib.metadata
import json
import math
from pathlib import Path
from shapely.geometry import Polygon,box
from .source_refs import file_hash as digest
from .module_contract import read_json
from .spatial_results import verify_result
from .workspace import allowed
from . import spatial_terminal_performance as performance,spatial_air_allocation as allocation,spatial_air_balance as balance
from . import ifc_spatial_terminals as native

inspect = native.inspect


def prepare(path,basis):
    report=performance.verify(path.parent)
    if path.name!='terminal-performance.json':raise ValueError('Exact verified performance report required')
    allocations=allocation.verify(Path(report['allocation_result']).parent);balances=balance.verify(Path(allocations['balance_result']).parent);producer=verify_result(balances['producer_result'])
    request_path=Path(producer['request']['path']);request=read_json(request_path)
    if request['capability']!='spatial.ifc-room-recognition':raise ValueError('Original saved IFC recognition required;no replacement IFC')
    source=(request_path.parent/request['sources']['ifc']['path']).resolve()
    source_hash = request["sources"]["ifc"]["sha256"]
    if not allowed(source) or digest(source) != source_hash or report["inputs"].get(str(source)) != source_hash:
        raise ValueError("Inherited IFC source differs")
    pins = dict(report["inputs"])
    pins[str(path)] = digest(path)
    pins[str(basis)] = digest(basis)
    for method in (performance.__file__, allocation.__file__, balance.__file__, __file__, *native.METHODS):
        file = Path(method).resolve()
        pins.setdefault(str(file), digest(file))
    choices=read_json(basis);spaces={s['id']:s for s in producer['payload']['spaces']};rows=[]
    ids={t['id'] for room in allocations['calculation']['rooms'].values() for t in room['allocation']['terminals']}
    if not isinstance(choices,dict) or set(choices)!=ids:raise ValueError('Envelope basis must cover every allocated terminal exactly')
    for guid,room in allocations['calculation']['rooms'].items():
        space=spaces[guid];boundary=Polygon(space['boundary_vertices'])
        for terminal in room['allocation']['terminals']:
            key=terminal['id'];choice=choices[key]
            if set(choice)!={'size_m','bottom_above_floor_m'}:raise ValueError('Exact envelope dimensions and bottom elevation basis required')
            for name,record in choice.items():
                if not isinstance(record,dict) or set(record)!={'value','unit','source','classification'} or record['unit']!='m' or not isinstance(record['source'],str) or not record['source'].strip() or record['classification'] not in ('given','measured','assumed','secondary_transcription','design_choice'):raise ValueError('Source-classified metre envelope basis required')
            size=choice['size_m']['value'];z=choice['bottom_above_floor_m']['value']
            if not isinstance(size,list) or len(size)!=3 or any(type(v) not in (int,float) or not math.isfinite(v) or v<=0 for v in size) or type(z) not in (int,float) or not math.isfinite(z) or z<0 or z+size[2]>space['height_m']:raise ValueError('Finite positive envelope within inherited room height required')
            x,y=terminal['center_m'];origin=[x-size[0]/2,y-size[1]/2,room['floor_elevation_m']+z]
            if not boundary.covers(box(origin[0],origin[1],origin[0]+size[0],origin[1]+size[1])):raise ValueError('Terminal envelope extends outside original room polygon')
            product=report['calculation']['terminals'][key]
            rows.append(dict(id=key,space_guid=guid,origin_m=origin,size_m=size,maximum_flow_L_s=terminal['maximum_flow_L_s'],minimum_flow_L_s=terminal['minimum_flow_L_s'],basis=choice,product=product['product']))
    if importlib.metadata.version('ifcopenshell')!='0.8.5':raise ValueError('Pinned IfcOpenShell0.8.5 required')
    return source,rows,pins


def run(path,basis,out):
    path,basis,out=[Path(p).resolve() for p in (path,basis,out)]
    if not all(allowed(p) for p in (path,basis,out)) or out.exists():raise ValueError('Selected sources and new IFC output required')
    source,rows,pins=prepare(path,basis)
    if any(out==Path(p) or out in Path(p).parents for p in pins):raise ValueError('IFC output overlaps source')
    target = out / "Terminal Envelope Study.ifc"
    native.write(source, target, rows)
    records = inspect(source, target, rows)
    if any(digest(Path(p))!=sha for p,sha in pins.items()):raise ValueError('IFC source/method changed')
    result=dict(performance=str(path),basis=str(basis),source_ifc=str(source),inputs=pins,ifc_sha256=digest(target),terminals=records,original_entities_unchanged=True,design_accepted=False,pending=['manufacturer shape fidelity','ports/system connectivity','physical clashes and installation','visual BIM review','ADPI and complete engineering acceptance'])
    (out/'terminal-ifc.json').write_text(json.dumps(result,indent=2),encoding='utf-8');return result


def verify(folder):
    folder=Path(folder).resolve()
    if not allowed(folder):raise ValueError('Selected IFC workspace required')
    result=read_json(folder/'terminal-ifc.json')
    if set(result)!={'performance','basis','source_ifc','inputs','ifc_sha256','terminals','original_entities_unchanged','design_accepted','pending'}:raise ValueError('Exact terminal IFC report required')
    path=Path(result['performance']);basis=Path(result['basis'])
    if not all(allowed(p) for p in (path,basis)) or result.get('design_accepted') is not False:raise ValueError('Selected unaccepted IFC source required')
    source,rows,pins=prepare(path,basis);target=folder/'Terminal Envelope Study.ifc'
    if result['inputs']!=pins or result['source_ifc']!=str(source) or result['ifc_sha256']!=digest(target) or any(digest(Path(p))!=sha for p,sha in pins.items()):raise ValueError('Terminal IFC source/output pins differ')
    if inspect(source,target,rows)!=result['terminals'] or result['original_entities_unchanged'] is not True:raise ValueError('Terminal IFC native replay differs')
    return result


def verify_workflow(tasks,root,plan_root,record):
    for task in tasks:
        if task['kind']!='spatial_terminal_ifc':continue
        folder=Path(root)/task['id']
        if not (folder/'terminal-ifc.json').is_file():
            if record[task['id']]['status']=='pass':raise ValueError('Passing BIM task lacks report')
            continue
        report=verify(folder)
        if Path(report['performance'])!=(Path(root)/task['depends_on']/'terminal-performance.json').resolve() or Path(report['basis'])!=(Path(plan_root)/task['basis']).resolve():raise ValueError('Spatial BIM task replaced declared inputs')
        expected=report['summary']['status'] if task['kind']=='spatial_terminal_coordination' else 'pass'
        if record[task['id']]['status']!=expected or record[task['depends_on']]['status']!='pass':raise ValueError('Spatial BIM task dependency/status differs')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('performance');parser.add_argument('--basis',required=True);parser.add_argument('--out',required=True)
    args=parser.parse_args();run(args.performance,args.basis,args.out)
