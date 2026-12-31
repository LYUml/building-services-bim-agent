"""Native short-stub straight friction using inherited flows/density and existing fluids engine."""
import argparse
import importlib.metadata
import json
import math
from pathlib import Path
import fluids.core as core
import fluids.friction as friction
from . import spatial_terminal_stubs as stubs,network
from . import ifc_spatial_stubs as native, terminal_stub_pressure
from .terminal_stub_pressure import point
from .source_refs import file_hash as digest
from .module_contract import read_json
from .workspace import allowed


def prepare(source,basis):
    before=digest(source);report=stubs.verify(source.parent)
    if source.name!='terminal-stubs.json':raise ValueError('Exact verified short-stub report required')
    pins=dict(report['inputs']);pins[str(source)]=before;pins[str(basis)]=digest(basis)
    def pinned_json(path):
        path=Path(path).resolve();expected=pins.get(str(path))
        if expected is None or not allowed(path) or digest(path)!=expected:raise ValueError('Inherited analysis ancestry changed or omitted')
        data=read_json(path)
        if digest(path)!=expected:raise ValueError('Analysis ancestry changed while reading')
        return data
    inlet=pinned_json(report['inlets']);envelopes=pinned_json(inlet['terminal_ifc']);performance=pinned_json(envelopes['performance']);allocation=pinned_json(performance['allocation_result']);balance=pinned_json(allocation['balance_result'])
    spec=read_json(basis)
    if not isinstance(spec,dict) or set(spec)!={'dynamic_viscosity_pa_s','roughness_m'}:raise ValueError('Viscosity and roughness basis only;replacement flow,length,bore or density forbidden')
    for key,row in spec.items():
        if not isinstance(row,dict) or set(row)!={'value','unit','source','classification'} or type(row['value']) not in (int,float) or not math.isfinite(row['value']) or (row['value']<0 if key=='roughness_m' else row['value']<=0) or row['unit']!=('m' if key=='roughness_m' else 'Pa.s') or not isinstance(row['source'],str) or not row['source'].strip() or row['classification'] not in ('given','measured','assumed','secondary_transcription','design_choice'):raise ValueError('Explicit source-classified viscosity/roughness with SI units required')
    if importlib.metadata.version('fluids')!='1.3.1':raise ValueError('Pinned fluids1.3.1 required')
    target=source.parent/'Terminal Stub Study.ifc';pins[str(target)]=report['ifc_sha256']
    for method in (stubs.__file__, native.__file__, terminal_stub_pressure.__file__, network.__file__, core.__file__, friction.__file__, __file__):
        file = Path(method).resolve()
        pins.setdefault(str(file), digest(file))
    rows, requests = {}, []
    for terminal, section, flows in native.straight_sections(target, report["stubs"]):
        density = balance["calculation"]["room_balances"][section["space_guid"]]["inputs"]["density"]
        diameter = section["native_internal_diameter_m"]
        length = section["native_length_m"]
        dz = section["outlet_point_m"][2] - section["inlet_point_m"][2]
        cases = {}
        for name, flow in flows.items():
            cases[name] = point(flow, diameter, length, density["value"], spec["dynamic_viscosity_pa_s"]["value"], spec["roughness_m"]["value"], dz)
            if cases[name]["status"] == "pending":
                requests.append(dict(terminal=terminal, condition=name, code="transitional_flow_method_required", reynolds=cases[name]["reynolds"]))
        rows[terminal] = dict(section, inherited_density=density, length_over_diameter=length / diameter, cases=cases)
    if digest(source)!=before or any(digest(Path(p))!=sha for p,sha in pins.items()):raise ValueError('Straight-friction source/method changed')
    calculation=dict(schema='bsa.terminal-straight-friction/1',coordinate_frame=balance['calculation']['coordinate_frame'],units=dict(flow='L/s',length='m',pressure='Pa'),basis=spec,terminals=rows,status='pending' if requests else 'calculated',data_requests=requests,
        engineering_status='pending',fully_developed_flow_verified=False,air_state_verified=False,whole_system_pressure_complete=False,fan_selection_complete=False,regulatory_acceptance=False,design_accepted=False,
        scope='Incompressible constant-property fully-developed straight-wall friction component only;short-duct entrance/developing-flow applicability is unverified. Signed rho*g*dz is a separate geometric diagnostic,not fan duty or ambient-reference pressure. No parallel pressure sum,minor losses,terminal total/static pressure or whole-network acceptance')
    return calculation,pins


def run(source,basis,out):
    source,basis,out=[Path(p).resolve() for p in (source,basis,out)]
    if not all(allowed(p) for p in (source,basis,out)) or out.exists():raise ValueError('Selected stub source,basis and fresh analysis output required')
    calculation,pins=prepare(source,basis)
    if any(out==Path(p) or out in Path(p).parents for p in pins):raise ValueError('Analysis output overlaps source inputs')
    result=dict(stubs=str(source),basis=str(basis),inputs=pins,calculation=calculation,design_accepted=False)
    out.mkdir(parents=True);(out/'straight-friction.json').write_text(json.dumps(result,indent=2),encoding='utf-8');return result


def verify(folder):
    folder=Path(folder).resolve()
    if not allowed(folder):raise ValueError('Selected friction workspace required')
    result=read_json(folder/'straight-friction.json')
    if set(result)!={'stubs','basis','inputs','calculation','design_accepted'} or result['design_accepted'] is not False:raise ValueError('Exact unaccepted straight-friction report required')
    source=Path(result['stubs']);basis=Path(result['basis'])
    if not allowed(source) or not allowed(basis):raise ValueError('Selected original analysis sources required')
    calculation,pins=prepare(source,basis)
    if pins!=result['inputs'] or calculation!=result['calculation']:raise ValueError('Straight-friction result differs from source/native replay')
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('source');parser.add_argument('--basis',required=True);parser.add_argument('--out',required=True)
    args=parser.parse_args();run(args.source,args.basis,args.out)
