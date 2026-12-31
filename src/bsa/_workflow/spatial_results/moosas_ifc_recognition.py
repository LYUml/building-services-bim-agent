"""Bind MOOSAS room recognition to the original IFC, settings and nested result."""
from pathlib import Path

from .. import module_runtime
from . import moosas_recognition
from .moosas_recognition import PIN, PAYLOAD, ACCEPTANCE_SCOPE
from ..module_contract import read_json

EVIDENCE_METHODS = (
    'spatial_results/__init__.py', 'providers/moosas_ifc_recognition.py',
    'spatial_results/moosas_recognition.py', 'providers/moosas_recognition.py',
)
CAPABILITY='spatial.ifc-room-recognition'
DESCRIPTION=dict(id='moosas.ifc-room-recognition',version='1',license='Apache-2.0',upstream_commit=PIN)


def validate_request(request):
    if request['capability']!=CAPABILITY or set(request['sources'])!={'ifc','settings'}:
        raise ValueError('Native room recognition requires exact ifc/settings sources')


def settings(path):
    from ..ifc_space_surfaces import read_settings
    return read_settings(path)


def verify_evidence(result,result_path):
    if result['execution']['status']!='completed':return
    request_path=Path(result['request']['path']);request=read_json(request_path)
    paths={k:(request_path.parent/v['path']).resolve() for k,v in request['sources'].items()}
    root=Path(result_path).parent
    nested=module_runtime.SavedResult(root/'recognition/result.json').verify(moosas_recognition)
    generated=root/'intake/request.json';data=read_json(generated)
    if Path(nested['request']['path']).resolve()!=generated.resolve() or nested['provider']['id']!='moosas.surface-room-recognition' or nested['execution']['status']!='completed':raise ValueError('Nested native recognition identity differs')
    if any(data[k]!=request[k] for k in ('project_id','scenario_id','coordinate_frame')):raise ValueError('Nested source recognition frame/project differs')
    if (generated.parent/data['sources']['ifc_source']['path']).resolve()!=paths['ifc']:raise ValueError('Nested recognition replaced original IFC')
    if any(result['inputs'].get(p)!=sha for p,sha in nested['inputs'].items()):raise ValueError('Native recognition source/method evidence differs')
    expectation=read_json(generated.parent/data['sources']['expectations']['path'])
    if any(expectation[k]!=v for k,v in settings(paths['settings']).items()):raise ValueError('Native recognition changed source tolerances')
    if result['payload']!=nested['payload']:raise ValueError('Common native recognition payload differs from verified nested result')
