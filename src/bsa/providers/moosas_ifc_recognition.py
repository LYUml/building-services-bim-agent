"""Compose saved-native IFC intake and the existing isolated MOOSAS recognizer."""
from bsa import module_source
import json
from ..source_refs import file_hash as digest
from ..module_contract import read_json
from .. import module_runtime
from ..workspace import allowed
from ..spatial_results import moosas_ifc_recognition as EVIDENCE
from ..spatial_results.moosas_ifc_recognition import (
    CAPABILITY, DESCRIPTION, validate_request, settings, verify_evidence,
    PIN, PAYLOAD, ACCEPTANCE_SCOPE,
)


def execute(request,paths,runtime,out):
    from ..ifc_space_surfaces import run as intake
    from . import moosas_recognition
    pins={str(module_source(p)):digest(module_source(p)) for p in ('ifc_space_surfaces.py','solid_clash.py','spatial_recognition_check.py','providers/moosas_recognition.py')}
    def outcome(status,code,message):return dict(status=status,diagnostics=[dict(code=code,message=message)],payload=None,pins=pins)
    try:values=settings(paths['settings'])
    except (ValueError,OSError,KeyError) as exc:return outcome('failed','invalid_source_settings',str(exc))
    if not allowed(out) or any(not allowed(p) for p in paths.values()):
        return outcome('unavailable','runtime_incompatible','Explicitly host-selected source/output workspace required')
    if bool(runtime.get('upstream')) != bool(runtime.get('deps')):
        return outcome('unavailable','runtime_missing','An external comparison requires both upstream and deps')
    try:
        intake(paths['ifc'],out/'intake',**values)
        nested=out/'intake/request.json';data=read_json(nested)
        for key in ('project_id','scenario_id','coordinate_frame'):data[key]=request[key]
        nested.write_text(json.dumps(data,indent=2),encoding='utf-8')
        result=module_runtime.run(nested,moosas_recognition,out/'recognition',runtime=runtime)
        pins.update(result['inputs'])
        if result['execution']['status']!='completed':return dict(status=result['execution']['status'],diagnostics=result['execution']['diagnostics'],payload=None,pins=pins)
    except ImportError as exc:return outcome('unavailable','native_source_runtime_unavailable',str(exc))
    except (ValueError,OSError,KeyError,TypeError,RuntimeError) as exc:return outcome('failed','native_recognition_failed',str(exc))
    return dict(status='completed',diagnostics=[],payload=result['payload'],pins=pins)
