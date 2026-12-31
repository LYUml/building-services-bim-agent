"""Add explicitly sourced logical inlet ports to verified terminal envelopes."""
import argparse
import json
import math
from pathlib import Path
import numpy as np
from .source_refs import file_hash as digest
from .module_contract import read_json
from .workspace import allowed
from . import spatial_terminal_ifc as author
from . import ifc_spatial_inlets as native

inspect = native.inspect
stable = native.stable


def prepare(source,basis):
    report=author.verify(source.parent)
    if source.name!='terminal-ifc.json':raise ValueError('Exact verified terminal IFC report required')
    target=source.parent/'Terminal Envelope Study.ifc'
    pins = dict(report["inputs"])
    pins[str(source)] = digest(source)
    pins[str(target)] = report["ifc_sha256"]
    pins[str(basis)] = digest(basis)
    for method in (author.__file__, __file__, *native.METHODS):
        file = Path(method).resolve()
        pins.setdefault(str(file), digest(file))
    data=read_json(basis);terminals={r['id']:r for r in report['terminals']}
    if not isinstance(data,dict) or set(data)!=set(terminals):raise ValueError('Inlet basis must cover every terminal exactly')
    frames = native.envelope_frames(target, terminals)
    rows=[];systems={};classes={'given','measured','assumed','secondary_transcription','design_choice'}
    for name,terminal in terminals.items():
        row=data[name]
        if not isinstance(row,dict) or set(row)!={'offset_m','outward_axis','diameter_m','system'}:raise ValueError('Exact inlet position,axis,diameter and system basis required')
        for key,record in row.items():
            fields={'id','predefined_type','source','classification'} if key=='system' else {'value','unit','source','classification'}
            if not isinstance(record,dict) or set(record)!=fields or not isinstance(record['source'],str) or not record['source'].strip() or not isinstance(record['classification'],str) or record['classification'] not in classes:raise ValueError('Source-classified inlet/system quantities required')
            if key!='system' and record['unit']!=('1' if key=='outward_axis' else 'm'):raise ValueError('Explicit SI inlet units required')
        group=row['system']
        if not isinstance(group['id'],str) or not group['id'].strip() or group['predefined_type'] not in ('AIRCONDITIONING','VENTILATION'):raise ValueError('Explicit air-system identity/type required')
        if group['id'] in systems and systems[group['id']]!=group:raise ValueError('Repeated system identity has conflicting basis')
        systems[group['id']]=group
        size, matrix = frames[name]
        offset=row['offset_m']['value'];normal=row['outward_axis']['value'];diameter=row['diameter_m']['value']
        if any(not isinstance(v,list) or len(v)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in v) for v in (offset,normal)) or type(diameter) not in (int,float) or not math.isfinite(diameter) or diameter<=0:raise ValueError('Finite inlet vectors and positive diameter required')
        axes=[i for i,x in enumerate(normal) if x!=0]
        if len(axes)!=1 or abs(normal[axes[0]])!=1:raise ValueError('Envelope inlet requires one cardinal outward unit axis')
        axis=axes[0];face=size[axis] if normal[axis]>0 else 0
        if abs(offset[axis]-face)>1e-8 or any(offset[i]-diameter/2<0 or offset[i]+diameter/2>size[i] for i in range(3) if i!=axis):raise ValueError('Declared circular inlet must fit its outward envelope face')
        point=(matrix@np.array([*offset,1.]))[:3];direction=matrix[:3,:3]@np.array(normal)
        rows.append(dict(id=name,guid=terminal['guid'],point_m=point.tolist(),axis=direction.tolist(),diameter_m=diameter,basis=row))
    return target,rows,systems,pins


def run(source,basis,out):
    source,basis,out=[Path(p).resolve() for p in (source,basis,out)]
    if not all(allowed(p) for p in (source,basis,out)) or out.exists():raise ValueError('Selected source/basis and new inlet output required')
    before=digest(source);target,rows,systems,pins=prepare(source,basis)
    if before!=pins[str(source)] or any(out==Path(p) or out in Path(p).parents for p in pins):raise ValueError('Inlet source changed or output overlaps sources')
    output = out / "Terminal Inlet Study.ifc"
    native.write(target, output, rows, systems)
    records = inspect(target, output, rows, systems)
    if any(digest(Path(p))!=sha for p,sha in pins.items()):raise ValueError('Inlet source/method changed')
    result=dict(terminal_ifc=str(source),basis=str(basis),inputs=pins,ifc_sha256=digest(output),inlets=records,original_entities_unchanged=True,design_accepted=False,
        scope='Source-classified logical SINK ports on envelope faces and declared air-system groups only;no body opening,duct connection,physical joint or installed product is inferred')
    (out/'terminal-inlets.json').write_text(json.dumps(result,indent=2),encoding='utf-8');return result


def verify(folder):
    folder=Path(folder).resolve()
    if not allowed(folder):raise ValueError('Selected inlet workspace required')
    result=read_json(folder/'terminal-inlets.json')
    if set(result)!={'terminal_ifc','basis','inputs','ifc_sha256','inlets','original_entities_unchanged','design_accepted','scope'} or result['design_accepted'] is not False:raise ValueError('Exact unaccepted inlet report required')
    source=Path(result['terminal_ifc']);basis=Path(result['basis'])
    if not all(allowed(p) for p in (source,basis)):raise ValueError('Selected original inlet sources required')
    target,rows,systems,pins=prepare(source,basis);output=folder/'Terminal Inlet Study.ifc'
    if pins!=result['inputs'] or any(digest(Path(p))!=sha for p,sha in pins.items()) or digest(output)!=result['ifc_sha256']:raise ValueError('Inlet source/output pins differ')
    if inspect(target,output,rows,systems)!=result['inlets'] or result['original_entities_unchanged'] is not True:raise ValueError('Saved inlet replay differs')
    return result


def verify_workflow(tasks,root,plan_root,record):
    for task in tasks:
        if task['kind']!='spatial_terminal_inlets':continue
        folder=Path(root)/task['id']
        if not (folder/'terminal-inlets.json').is_file():
            if record[task['id']]['status']=='pass':raise ValueError('Passing inlet task lacks report')
            continue
        report=verify(folder)
        if Path(report['terminal_ifc'])!=(Path(root)/task['depends_on']/'terminal-ifc.json').resolve() or Path(report['basis'])!=(Path(plan_root)/task['basis']).resolve():raise ValueError('Inlet task replaced declared producer/basis')
        if record[task['id']]['status']!='pass' or record[task['depends_on']]['status']!='pass':raise ValueError('Inlet task execution dependency differs')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('source');parser.add_argument('--basis',required=True);parser.add_argument('--out',required=True)
    args=parser.parse_args();run(args.source,args.basis,args.out)
