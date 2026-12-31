"""Match box-space geometry against the retained IFC exchange."""
from pathlib import Path

from ..source_refs import file_hash as digest

EVIDENCE_METHODS = ('spatial_results/__init__.py', 'providers/ifc_boxes.py')
CAPABILITY='spatial.ifc-boxes.exchange'
PAYLOAD='bsa.spatial-boxes/1'
DESCRIPTION=dict(id='ifcopenshell.box-spaces',version='0.8.5',license='LGPL-3.0-or-later')


def validate_request(request):
    if request['capability']!=CAPABILITY or set(request['sources'])!={'ifc','binding'}:raise ValueError('IFC box provider requires exact ifc/binding sources')


def verify_evidence(result,result_path):
    if result['execution']['status']!='completed':return
    from ..module_contract import read_json,spatial_projection
    try:
        root=Path(result_path).parent;report=read_json(root/'native-exchange.json')
        request_path=Path(result['request']['path']);request=read_json(request_path)
        source=(request_path.parent/request['sources']['ifc']['path']).resolve()
        if read_json(root/'process.json')['returncode']!=0 or report['geometry']['ifc_sha256']!=digest(source):raise ValueError('Native spatial source/process differs')
        expected=spatial_projection(request['coordinate_frame'],report['geometry'],report['payload']['contacts'])
        if expected!=report['payload'] or expected!=result['payload']:raise ValueError('Common spatial payload differs from retained native audit')
    except (OSError,ValueError,KeyError,TypeError) as exc:raise ValueError('Invalid native spatial evidence: '+str(exc)) from exc
