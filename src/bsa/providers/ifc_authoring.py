"""Launch the pinned IfcOpenShell worker for source-backed BIM authoring."""
import importlib.metadata
import json
import subprocess
import sys

from .. import ifc_model_evidence as EVIDENCE
from ..ifc_model_evidence import (
    ACCEPTANCE_SCOPE, CAPABILITY, DESCRIPTION, PAYLOAD, ROOT, _method_pins, _payload,
    validate_request, verify_evidence,
)
from ..source_refs import file_hash as digest


def execute(request,paths,runtime,out):
    pins=_method_pins()
    def outcome(status,code,message):return dict(status=status,diagnostics=[dict(code=code,message=message)],payload=None,pins=pins)
    try:
        if importlib.metadata.version('ifcopenshell')!=DESCRIPTION['version']:return outcome('unavailable','runtime_incompatible','Pinned IfcOpenShell0.8.5 required')
    except importlib.metadata.PackageNotFoundError:return outcome('unavailable','runtime_missing','IfcOpenShell0.8.5 is not installed')
    native=out/'native'
    try:process=subprocess.run([sys.executable,'-m','bsa.bim',str(paths['project']),'--out',str(native)],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=180)
    except OSError as exc:return outcome('unavailable','runtime_launch_failed',str(exc))
    except subprocess.TimeoutExpired as exc:return outcome('failed','provider_timeout',str(exc))
    (out/'provider.stdout.txt').write_text(process.stdout,encoding='utf-8');(out/'provider.stderr.txt').write_text(process.stderr,encoding='utf-8')
    (out/'process.json').write_text(json.dumps(dict(returncode=process.returncode)),encoding='utf-8')
    if process.returncode!=0:return outcome('failed','native_authoring_failed','Native authoring did not complete;inspect retained logs')
    try:
        payload=_payload(request,digest(paths['project']),native)
    except (OSError,ValueError,KeyError) as exc:return outcome('failed','provider_evidence_invalid',str(exc))
    return dict(status='completed',diagnostics=[],payload=payload,pins=pins)
