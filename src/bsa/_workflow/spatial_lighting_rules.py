"""Bind neutral saved-space geometry to the existing source-pinned office LPD rules."""
import argparse
import json
from pathlib import Path

from . import spatial_lighting_input
from .module_contract import read_json
from .regulations import method_paths, source_paths
from .source_refs import file_hash as digest
from .spatial_lighting_input import prepare
from .spatial_results import verify_result


def input_paths(basis,pack,sources):
    pack=Path(pack).resolve();data=read_json(pack)
    # Known methods are checked before native execution or output creation.
    if not data.get('rules') or any(r['method']!='office_lighting_power_density' for r in data['rules']):raise ValueError('Office LPD rule method required')
    official=source_paths(data,sources)
    methods = {Path(__file__), Path(spatial_lighting_input.__file__), *method_paths(data)}
    return {Path(basis).resolve(),pack,*methods,*[p for p in official if p.is_file()]},official


def run(producer,basis,pack,sources,out):
    producer,basis,pack,sources,out=[Path(p).resolve() for p in (producer,basis,pack,sources,out)]
    result=verify_result(producer);paths,official=input_paths(basis,pack,sources)
    pins={str(p):digest(p) for p in paths|{producer}};pins.update(result['inputs'])
    source_snapshot={str(p):digest(p) if p.is_file() else None for p in official}
    if out.exists() or any(out==Path(p) or out in Path(p).parents for p in [*pins,*source_snapshot]):raise ValueError('New rule output separate from sources required')
    data=read_json(pack);projects=prepare(result,read_json(basis),data)
    checks, status = spatial_lighting_input.assess(data, projects, sources)
    verify_result(producer)
    if any(digest(Path(p))!=sha for p,sha in pins.items()) or any((digest(Path(p)) if Path(p).is_file() else None)!=sha for p,sha in source_snapshot.items()):raise ValueError('Spatial lighting rule source changed')
    out.mkdir(parents=True)
    (out/'bound-space-projects.json').write_text(json.dumps(projects,indent=2),encoding='utf-8')
    report=dict(inputs=pins,producer_result=str(producer),basis=str(basis),pack=str(pack),sources=str(sources),space_checks=checks,status=status,
        source_snapshot=source_snapshot,missing_sources=[p for p,h in source_snapshot.items() if h is None],
        regulatory_compliance='not_established',design_accepted=False,
        scope='Geometry-bound selected office LPD checks only;statutory area,watts,inventory and applicability remain sourced assertions;no circuit,photometry,controls or full compliance acceptance')
    report['artifacts']={'bound-space-projects.json':digest(out/'bound-space-projects.json')}
    (out/'spatial-lighting-rules.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report


def verify(folder):
    folder=Path(folder);report=read_json(folder/'spatial-lighting-rules.json')
    for name,sha in report['inputs'].items():
        if digest(Path(name))!=sha:raise ValueError('Spatial lighting rule input changed')
    for name,sha in report['source_snapshot'].items():
        if (digest(Path(name)) if Path(name).is_file() else None)!=sha:raise ValueError('Official rule source availability changed;execute a new run')
    producer = Path(report['producer_result'])
    result = verify_result(producer)
    paths, official = input_paths(report['basis'], report['pack'], report['sources'])
    pins = {str(p): digest(p) for p in paths | {producer}} | result['inputs']
    if report['inputs'] != pins or set(report['source_snapshot']) != {str(p) for p in official}:
        raise ValueError('Spatial lighting source or method inventory differs')
    data = read_json(report['pack'])
    projects = prepare(result, read_json(report['basis']), data)
    if read_json(folder/'bound-space-projects.json')!=projects or digest(folder/'bound-space-projects.json')!=report['artifacts']['bound-space-projects.json']:raise ValueError('Spatial lighting rule binding changed')
    expected, status = spatial_lighting_input.assess(data, projects, report['sources'])
    if report['space_checks']!=expected or report['status']!=status:raise ValueError('Spatial lighting rule result differs from replay')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('producer')
    for key in ('basis','pack','sources','out'):parser.add_argument('--'+key,required=True)
    args=parser.parse_args();result=run(args.producer,args.basis,args.pack,args.sources,args.out)
    print(result['status']+';full compliance not established');raise SystemExit(0 if result['status']=='pass' else 2)
