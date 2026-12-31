"""Author explicit straight hollow inlet stubs using existing circular-wall geometry."""
import argparse
import json
import math
from pathlib import Path
from .source_refs import file_hash as digest
from .module_contract import read_json
from .workspace import allowed
from . import spatial_terminal_inlets as inlets
from . import ifc_spatial_stubs as native

inspect = native.inspect


def prepare(source,basis):
    before=digest(source);report=inlets.verify(source.parent)
    if source.name!='terminal-inlets.json':raise ValueError('Exact verified inlet report required')
    target=source.parent/'Terminal Inlet Study.ifc'
    pins = dict(report["inputs"])
    pins[str(source)] = before
    pins[str(target)] = report["ifc_sha256"]
    pins[str(basis)] = digest(basis)
    for method in (inlets.__file__, __file__, *native.METHODS):
        file = Path(method).resolve()
        pins.setdefault(str(file), digest(file))
    bases=read_json(basis);records={r['terminal']:r for r in report['inlets']}
    if not isinstance(bases,dict) or set(bases)!=set(records):raise ValueError('Complete explicit inlet-stub basis required')
    frames = native.inlet_frames(target, records)
    rows=[]
    for name,record in records.items():
        basis_row=bases[name]
        if not isinstance(basis_row,dict) or set(basis_row)!={'length_m','internal_diameter_m','wall_thickness_m'}:raise ValueError('Explicit stub length,bore and wall basis required;no route override')
        values={}
        for key,row in basis_row.items():
            if not isinstance(row,dict) or set(row)!={'value','unit','source','classification'} or row['unit']!='m' or not isinstance(row['source'],str) or not row['source'].strip() or row['classification'] not in ('given','measured','assumed','secondary_transcription','design_choice'):raise ValueError('Source-classified metre stub dimensions required')
            value=row['value']
            if type(value) not in (int,float) or not math.isfinite(value) or value<=0:raise ValueError('Positive finite stub dimensions required')
            values[key]=value
        if not math.isclose(values['internal_diameter_m'],record['diameter_m'],rel_tol=0,abs_tol=1e-8):raise ValueError('Direct stub bore must match nominal inlet;physical bore applicability remains unverified')
        rows.append(native.stub_row(name, frames[name], values, basis_row))
    if digest(source)!=before:raise ValueError('Inlet producer changed')
    return target,rows,pins


def run(source,basis,out):
    source,basis,out=[Path(p).resolve() for p in (source,basis,out)]
    if not all(allowed(p) for p in (source,basis,out)) or out.exists():raise ValueError('Selected inlet source,basis and fresh output required')
    target,rows,pins=prepare(source,basis)
    if any(out==Path(p) or out in Path(p).parents for p in pins):raise ValueError('Stub output overlaps source inputs')
    output = out / "Terminal Stub Study.ifc"
    native.write(target, output, rows)
    records = inspect(target, output, rows)
    inlets.verify(source.parent)
    if any(digest(Path(p))!=sha for p,sha in pins.items()):raise ValueError('Stub source/method changed')
    result=dict(inlets=str(source),basis=str(basis),inputs=pins,ifc_sha256=digest(output),stubs=records,original_entities_unchanged=True,network_continuity_verified=False,design_accepted=False,
        scope='Explicit straight hollow short ducts and directed coincident inlet links only;upstream ends remain open. Terminal envelopes retain closed bodies,no physical neck/opening or whole-network airflow continuity is proven')
    (out/'terminal-stubs.json').write_text(json.dumps(result,indent=2),encoding='utf-8');return result


def verify(folder):
    folder=Path(folder).resolve()
    if not allowed(folder):raise ValueError('Selected stub workspace required')
    result=read_json(folder/'terminal-stubs.json')
    if set(result)!={'inlets','basis','inputs','ifc_sha256','stubs','original_entities_unchanged','network_continuity_verified','design_accepted','scope'} or result['design_accepted'] is not False or result['network_continuity_verified'] is not False:raise ValueError('Exact unaccepted stub report required')
    source=Path(result['inlets']);basis=Path(result['basis'])
    if not allowed(source) or not allowed(basis):raise ValueError('Selected original stub sources required')
    target,rows,pins=prepare(source,basis);output=folder/'Terminal Stub Study.ifc'
    if result['inputs']!=pins or result['ifc_sha256']!=digest(output) or any(digest(Path(p))!=sha for p,sha in pins.items()):raise ValueError('Stub source/output pins differ')
    if inspect(target,output,rows)!=result['stubs'] or result['original_entities_unchanged'] is not True:raise ValueError('Stub native replay differs')
    return result


def verify_workflow(tasks,root,plan_root,record):
    for task in tasks:
        if task['kind']!='spatial_terminal_stubs':continue
        folder=Path(root)/task['id']
        if not (folder/'terminal-stubs.json').is_file():
            if record[task['id']]['status']=='pass':raise ValueError('Passing stub task lacks report')
            continue
        report=verify(folder)
        if Path(report['inlets'])!=(Path(root)/task['depends_on']/'terminal-inlets.json').resolve() or Path(report['basis'])!=(Path(plan_root)/task['basis']).resolve():raise ValueError('Stub task replaced declared inlet/basis')
        if record[task['id']]['status']!='pass' or record[task['depends_on']]['status']!='pass':raise ValueError('Stub task execution dependency differs')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('source');parser.add_argument('--basis',required=True);parser.add_argument('--out',required=True)
    args=parser.parse_args();run(args.source,args.basis,args.out)
