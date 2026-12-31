"""Source-bound diffuser catalogue pressures; NC rows retained without interpolation."""
import argparse
import html
import json
from pathlib import Path

from . import terminal_catalogue
from .delivery import context
from .project_inputs import local_path
from .source_refs import file_hash as digest
from .terminal_catalogue import calculate
from .terminal_throw import evaluate
from .workflow import verify


def settings_inputs(settings):
    """Also bind the report implementation for callers preparing a package."""
    spec, pins = terminal_catalogue.settings_inputs(settings)
    path = Path(__file__).resolve()
    pins[str(path)] = digest(path)
    return spec, pins


def run(plan,directory,lookup_task,settings,output):
    plan,directory,settings,output=[Path(p).resolve() for p in (plan,directory,settings,output)]
    source,workflow,integrity=context(plan,directory)
    if not integrity['integrity_pass']:raise ValueError('Current workflow integrity required')
    tasks={t['id']:t for t in source['tasks']}
    if lookup_task not in tasks or tasks[lookup_task]['kind']!='terminal_throw' or workflow['tasks'][lookup_task]['status']!='pass':
        raise ValueError('Exact passing terminal lookup task required')
    spec,settings_pins=settings_inputs(settings)
    document=local_path(settings.parent,spec['source']);catalogue=local_path(settings.parent,spec['catalogue'])
    project=local_path(plan.parent,tasks[lookup_task]['project'])
    original_project=json.loads(project.read_text(encoding='utf-8-sig'))
    original_catalogue=(project.parent/original_project['catalogue']).resolve()
    old=json.loads(original_catalogue.read_text(encoding='utf-8-sig'));new=json.loads(catalogue.read_text(encoding='utf-8-sig'))
    if old.get('source_sha256')!=spec['source_sha256'] or new.get('source_sha256')!=spec['source_sha256']:
        raise ValueError('Original lookup and pressure table must share the same source document')
    if len(old['rows'])!=len(new['rows']):raise ValueError('Exact original catalogue row coverage required')
    for a,b in zip(old['rows'],new['rows']):
        for key in ('flow_L_s','T025_m','static_pressure_Pa','total_pressure_Pa','NC','NC_qualifier'):
            if key in a and a[key]!=b.get(key):raise ValueError('Original lookup catalogue row differs from performance table')
    for key in ('model','locator','damper'):
        if key in old and new.get(key)!=old[key]:raise ValueError('Original product identity differs')
    lookup=directory/lookup_task/'terminal-results.json'
    pins={str(p):digest(p) for p in (plan,directory/'workflow.json',lookup,settings,document,catalogue,original_catalogue,Path(__file__))}
    pins.update(settings_pins);pins[str(original_catalogue)]=original_project['catalogue_sha256']
    producer=tasks[lookup_task].get('depends_on')
    if producer:
        allocation=directory/producer/'allocation.json'
        pins[str(allocation)]=digest(allocation)
        allocated=json.loads(allocation.read_text(encoding='utf-8-sig'))
        turndown=allocated['turndown'];flow_rows=allocated['terminals']
    else:turndown=original_project['turndown'];flow_rows=original_project['terminals']
    flows={t['id']:t['maximum_flow_L_s'] for t in flow_rows}
    if len(flows)!=len(flow_rows):raise ValueError('Unique source flow inventory required')
    if output.exists() or any(output==Path(p) or output in Path(p).parents for p in pins) or output.is_relative_to(directory):
        raise ValueError('New output outside workflow and separate from all sources required')
    data=json.loads(lookup.read_text(encoding='utf-8-sig'));terminals=[]
    if len(data['terminals'])!=len(flows) or {t['id'] for t in data['terminals']}!=set(flows):
        raise ValueError('Exact source terminal flow inventory required')
    for terminal in data['terminals']:
        directions=list(terminal['directions'].values())
        if not directions:raise ValueError('Nonempty original directions required')
        maximum=flows[terminal['id']];minimum=maximum*turndown
        for direction in directions:
            expected=evaluate(old['rows'],maximum_flow_L_s=maximum,turndown=turndown,characteristic_length_m=direction['characteristic_length_m'])
            if direction!=expected:raise ValueError('Original directional lookup differs from replay or inherited flow')
        terminals.append(dict(id=terminal['id'],cases={name:calculate(new['rows'],q) for name,q in (('maximum',maximum),('minimum',minimum))}))
    if not terminals or len({r['id'] for r in terminals})!=len(terminals):raise ValueError('Unique nonempty terminal inventory required')
    result=dict(inputs=pins,lookup_task=lookup_task,conditions=spec['conditions'],terminals=terminals,
        pressure_method='Piecewise linear interpolation of original published pressure columns;design approximation,not a fitted physical loss model',
        acoustic_scope='NC retained only at exact catalogue flows;otherwise adjacent published rows are references,not bounds or an interpolated acoustic result. Room absorption and multiple-source room acoustics remain unverified.',
        scope='Catalogue terminal operating points only. Static and total pressures remain separate;do not add both or sum parallel terminals. VAV,flex,rigid ducts,fittings,installation,boundaries and full fan pressure remain unresolved.',
        fan_pressure_complete=False,ADPI_verified=False,design_accepted=False)
    if any(digest(Path(p))!=sha for p,sha in pins.items()) or not verify(directory)['integrity_pass']:
        raise ValueError('Terminal performance evidence changed during calculation')
    output.mkdir(parents=True)
    (output/'performance.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    rows=[]
    for t in terminals:
        for name,c in t['cases'].items():
            values=[t['id'],name,format(c['flow_L_s'],'.3f'),c['static_pressure_Pa'],c['total_pressure_Pa'],c.get('nc_status',c['status']),json.dumps(c['nc_catalogue_rows'])]
            rows.append('<tr>'+''.join('<td>'+html.escape(str(v))+'</td>' for v in values)+'</tr>')
    text='<!doctype html><meta charset="utf-8"><title>Diffuser Operating Points</title><style>body{font:15px/1.5 Arial;margin:30px;color:#20343c}table{border-collapse:collapse}td,th{border:1px solid #bbcbd0;padding:7px}</style><h1>Diffuser Operating Points</h1>'
    text+=''.join('<p>'+html.escape(result[k])+'</p>' for k in ('conditions','pressure_method','acoustic_scope','scope'))
    text+='<table><tr>'+''.join('<th>'+h+'</th>' for h in ('Terminal','Condition','L/s','Static Pa','Total Pa','NC status','Published NC references'))+'</tr>'+''.join(rows)+'</table>'
    (output/'index.html').write_text(text,encoding='utf-8')
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('plan','workflow','lookup_task','settings'):p.add_argument(name)
    p.add_argument('--out',required=True);a=p.parse_args()
    r=run(a.plan,a.workflow,a.lookup_task,a.settings,a.out)
    print(len(r['terminals']),'source-bound terminal pressure pairs;full fan/acoustic design pending')
