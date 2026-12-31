"""Check the MOOSAS box-space exchange against its inputs and retained geometry."""
from pathlib import Path

from ..source_refs import file_hash as digest

EVIDENCE_METHODS = ('spatial_results/__init__.py', 'providers/moosas_exchange.py')
PIN='dbf4eb6ed955a1ba9d5052ed0e1d4a9f3411a66c'
CAPABILITY='spatial.ifc-boxes.exchange'
PAYLOAD='bsa.spatial-boxes/1'
DESCRIPTION=dict(id='moosas.box-space-exchange',version='1',upstream_commit=PIN,license='Apache-2.0')


def validate_request(request):
    if request['capability']!=CAPABILITY or set(request['sources'])!={'ifc','binding'}:raise ValueError('MOOSAS provider requires IFC-box exchange and exact ifc/binding sources')


def verify_evidence(result,result_path):
    if result['execution']['status']!='completed':return
    from ..module_contract import read_json,spatial_projection
    try:
        root=Path(result_path).parent;report=read_json(root/'exchange/exchange.json')
        request_path=Path(result['request']['path']);request=read_json(request_path)
        paths={k:(request_path.parent/r['path']).resolve() for k,r in request['sources'].items()}
        if report['inputs']!={str(p):digest(p) for p in paths.values()}:raise ValueError('MOOSAS retained input identity differs')
        process=read_json(root/'process.json')
        if process['returncode']!=0 or process['upstream_commit']!=PIN or report['upstream_commit']!=PIN:raise ValueError('MOOSAS process/pin differs')
        if report['geometry_exchange_pass'] is not True or report['simulation_executed'] is not False or not report['checks'] or not all(v is True for v in report['checks'].values()):raise ValueError('MOOSAS scoped exchange did not pass')
        if report['geometry']['ifc_sha256']!=digest(paths['ifc']):raise ValueError('MOOSAS geometry source differs')
        expected=spatial_projection(request['coordinate_frame'],report['geometry'],report['geometric_contacts'])
        if expected!=result['payload']:raise ValueError('Common spatial payload differs from retained MOOSAS audit')
    except (OSError,ValueError,KeyError,TypeError) as exc:raise ValueError('Invalid MOOSAS spatial evidence: '+str(exc)) from exc
