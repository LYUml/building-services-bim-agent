"""Execute epanet ifc water using the shared evidence contract."""
import importlib.metadata
import json
from pathlib import Path
import subprocess
import sys
from ..source_refs import file_hash as digest
from ..module_contract import read_json
from ..provider_workflow import epanet_water
from ..provider_workflow import epanet_ifc_water as EVIDENCE
from ..provider_workflow.epanet_ifc_water import (
    ACCEPTANCE_SCOPE as ACCEPTANCE_SCOPE,
    CAPABILITY as CAPABILITY,
    DESCRIPTION as DESCRIPTION,
    METHODS as METHODS,
    PAYLOAD as PAYLOAD,
    ROOT as ROOT,
    evidence as evidence,
    external_inputs as external_inputs,
    methods as methods,
    validate_request as validate_request,
    verify_evidence as verify_evidence,
)


def execute(request,paths,runtime,out):
    pins={str(p):digest(p) for p in methods()}
    def outcome(status,code,message):return dict(status=status,diagnostics=[dict(code=code,message=message)],payload=None,pins=pins)
    try:
        if any(importlib.metadata.version(k)!=v for k,v in [('wntr','1.5.0'),('ifcopenshell','0.8.5')]):return outcome('unavailable','runtime_incompatible','Pinned WNTR1.5.0 and IfcOpenShell0.8.5 required')
    except importlib.metadata.PackageNotFoundError:return outcome('unavailable','runtime_missing','Pinned water/native runtime required')
    command=[sys.executable,str(ROOT/'scripts/water_saved_graph.py')]
    for key,path in paths.items():command.extend(['--'+key,str(path)])
    folder=out/'bound';command.extend(['--out',str(folder)])
    try:process=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=300)
    except OSError as exc:return outcome('unavailable','runtime_launch_failed',str(exc))
    except subprocess.TimeoutExpired as exc:return outcome('failed','provider_timeout',str(exc))
    (out/'provider.stdout.txt').write_text(process.stdout,encoding='utf-8');(out/'provider.stderr.txt').write_text(process.stderr,encoding='utf-8')
    (out/'process.json').write_text(json.dumps(dict(returncode=process.returncode)),encoding='utf-8')
    if process.returncode not in (0,2) or not (folder/'water-binding.json').is_file():return outcome('failed','native_binding_failed','Saved IFC water binding failed;inspect retained logs')
    try:
        report=read_json(folder/'analysis/water.json')
        if report.get('engine_failure'):
            code=report['engine_failure']['kind'];log=(folder/'analysis/worker.log').read_text(encoding='utf-8',errors='replace')
            if code=='application_control_block' and 'application control policy' not in log.lower():raise ValueError('Unsupported policy diagnostic')
            return outcome('failed',code,'Water worker produced no verified hydraulic payload;inspect bound/analysis/worker.log')
        payload,raw=evidence(request,paths,folder)
        if process.returncode!=(0 if payload['status']=='pass' else 2):raise ValueError('Bound water process/status differs')
        library=epanet_water.native_library()
        if Path(raw['library']).resolve()!=library or digest(library)!=raw['library_sha256']:raise ValueError('Bound native EPANET library differs')
        pins[str(library)]=raw['library_sha256']
    except (OSError,ValueError,KeyError,TypeError) as exc:return outcome('failed','provider_evidence_invalid',str(exc))
    return dict(status='completed',diagnostics=[],payload=payload,pins=pins)
