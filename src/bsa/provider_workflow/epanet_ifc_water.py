"""Existing saved-native IFC water binding exposed as a common analysis provider."""
from bsa import module_source
from pathlib import Path
from ..source_refs import file_hash as digest
from ..module_contract import read_json
from . import epanet_water

ROOT=epanet_water.ROOT
EVIDENCE_METHODS = ('providers/epanet_ifc_water.py',)
CAPABILITY='analysis.water.ifc-steady-graph'
PAYLOAD='bsa.bound-water-graph/1'
DESCRIPTION=dict(id='wntr.ifc-steady',version='1',license='BSD-3-Clause AND LGPL-3.0-or-later')
ACCEPTANCE_SCOPE='Saved IFC hollow pipe/profile/port/selected-system agreement and steady water graph only;physical products,junction idealization,K,power,controls,HK and full acceptance remain separate'
METHODS=(*epanet_water.METHODS,'water_binding.py','ifc_drawing.py','circular_geometry.py','circular_elbow.py')


def methods():return [ROOT/'scripts/water_saved_graph.py',Path(epanet_water.__file__),*[module_source(n) for n in METHODS]]


def external_inputs():return epanet_water.external_inputs()


def validate_request(request):
    if request['capability']!=CAPABILITY or set(request['sources'])!={'project','ifc','binding'}:raise ValueError('Bound water requires exact project/ifc/binding sources')


def evidence(request,paths,folder):
    from ..water_binding import derive,reconcile
    binding=read_json(folder/'water-binding.json')
    if binding['inputs']!={str(p):digest(p) for p in paths.values()} or any(binding[k] is not True for k in ('inputs_unchanged','saved_ifc_match','ifc_copy_unchanged')):raise ValueError('Saved water binding evidence differs')
    if digest(folder/'model.ifc')!=digest(paths['ifc']):raise ValueError('Saved water model copy differs')
    for name,sha in binding['artifacts'].items():
        path=(folder/name).resolve()
        if not path.is_relative_to(folder.resolve()) or digest(path)!=sha:raise ValueError('Saved water binding artifact differs')
    template=read_json(paths['project']);mapping=read_json(paths['binding'])
    derived,geometry=derive(folder/'model.ifc',template,mapping)
    if derived!=read_json(folder/'network-input.json') or geometry!=read_json(folder/'geometry-binding.json'):raise ValueError('Native water derived geometry differs')
    reconcile(folder/'model.ifc',folder/'network-input.json',template,mapping)
    report,raw=epanet_water.checked_report(folder/'network-input.json',folder/'analysis')
    if binding['calculated_checks_pass']!=report['calculated_checks_pass']:raise ValueError('Native water numerical status differs')
    payload=epanet_water.common(request,report,folder/'analysis')
    payload.update(schema=PAYLOAD,geometry_bound=True)
    for key in ('raw','report'):payload[key]['path']='bound/'+payload[key]['path']
    for key,name in [('network_input','network-input.json'),('binding','water-binding.json'),('model','model.ifc')]:payload[key]=dict(path='bound/'+name,sha256=digest(folder/name))
    payload['model']['format']='IFC4'
    return payload,raw


def verify_evidence(result,result_path):
    if result['execution']['status']!='completed':return
    try:
        for path in methods():
            if result['inputs'].get(str(path))!=digest(path):raise ValueError('Bound water domain method pin differs')
        request_path=Path(result['request']['path']);request=read_json(request_path)
        paths={k:(request_path.parent/r['path']).resolve() for k,r in request['sources'].items()}
        folder=Path(result_path).parent;payload,raw=evidence(request,paths,folder/'bound')
        library=epanet_water.native_library()
        if Path(raw['library']).resolve()!=library or result['inputs'].get(str(library))!=raw['library_sha256']:raise ValueError('Bound native library pin differs')
        if payload!=result['payload'] or read_json(folder/'process.json')['returncode']!=(0 if payload['status']=='pass' else 2):raise ValueError('Common bound water evidence differs')
    except (OSError,ValueError,KeyError,TypeError) as exc:raise ValueError('Invalid retained bound-water evidence: '+str(exc)) from exc
