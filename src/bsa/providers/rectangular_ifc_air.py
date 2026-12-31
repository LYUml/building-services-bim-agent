"""Thin saved-IFC budget provider using existing geometry binding and fluids."""
from bsa import module_source
import importlib.metadata
import json
import subprocess
import sys
from .. import air_budget_evidence, bound_air_budget as EVIDENCE
from ..bound_air_budget import (
    ACCEPTANCE_SCOPE, CAPABILITY, DESCRIPTION, PAYLOAD, ROOT, validate_request,
    verify_evidence, verify_evidence as verify_numerical,
)
from ..source_refs import file_hash as digest
from ..module_contract import read_json


def execute(request,paths,runtime,out):
    script = EVIDENCE.SCRIPT
    pins = {str(p): digest(p) for p in (script, *(module_source(n) for n in EVIDENCE.EVIDENCE_METHODS))}
    def outcome(status,code,message):return dict(status=status,diagnostics=[dict(code=code,message=message)],payload=None,pins=pins)
    try:
        if any(importlib.metadata.version(k)!=v for k,v in [('fluids','1.3.1'),('ifcopenshell','0.8.5')]):return outcome('unavailable','runtime_incompatible','Pinned fluids1.3.1 and IfcOpenShell0.8.5 required')
    except importlib.metadata.PackageNotFoundError:return outcome('unavailable','runtime_missing','Pinned fluids and native IFC runtime required')
    bound=out/'bound';command=[sys.executable,str(script)]
    for key,path in paths.items():command.extend(['--'+key,str(path)])
    command.extend(['--out',str(bound)])
    try:process=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=180)
    except OSError as exc:return outcome('unavailable','runtime_launch_failed',str(exc))
    except subprocess.TimeoutExpired as exc:return outcome('failed','provider_timeout',str(exc))
    (out/'provider.stdout.txt').write_text(process.stdout,encoding='utf-8');(out/'provider.stderr.txt').write_text(process.stderr,encoding='utf-8')
    (out/'process.json').write_text(json.dumps(dict(returncode=process.returncode)),encoding='utf-8')
    if process.returncode not in (0,2) or not (bound/'network-binding.json').is_file():return outcome('failed','native_binding_failed','Saved native reconciliation/budget did not complete;inspect retained logs')
    try:
        report=read_json(bound/'analysis/network.json');binding=read_json(bound/'network-binding.json')
        if binding['inputs']!={str(p):digest(p) for p in paths.values()} or binding['saved_ifc_geometry_match'] is not True or binding['complete_source_duct_coverage'] is not True or report['fluids_version']!='1.3.1':raise ValueError('Saved native binding evidence differs')
        if report['input_sha256']!=digest(bound/'network-input.json') or binding['calculated_checks_pass']!=report['calculated_checks_pass']:raise ValueError('Derived input/result binding differs')
        if process.returncode!=(0 if report['calculated_checks_pass'] else 2):raise ValueError('Budget return code differs')
        payload = air_budget_evidence.payload(request, report, out, bound=True)
    except (OSError,ValueError,KeyError) as exc:return outcome('failed','provider_evidence_invalid',str(exc))
    return dict(status='completed',diagnostics=[],payload=payload,pins=pins)
