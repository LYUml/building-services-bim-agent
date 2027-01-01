"""Execute epanet water using the shared evidence contract."""
from bsa import module_source
import importlib.metadata
import json
from pathlib import Path
import subprocess
import sys
from ..source_refs import file_hash as digest
from ..module_contract import read_json
from ..provider_workflow import epanet_water as EVIDENCE
from ..provider_workflow.epanet_water import (
    ACCEPTANCE_SCOPE as ACCEPTANCE_SCOPE,
    CAPABILITY as CAPABILITY,
    DESCRIPTION as DESCRIPTION,
    METHODS as METHODS,
    PAYLOAD as PAYLOAD,
    ROOT as ROOT,
    checked_report as checked_report,
    common as common,
    external_inputs as external_inputs,
    native_library as native_library,
    validate_request as validate_request,
    verify_evidence as verify_evidence,
)


def execute(request,paths,runtime,out):
    pins={str(module_source(n)):digest(module_source(n)) for n in METHODS}
    def outcome(status,code,message):return dict(status=status,diagnostics=[dict(code=code,message=message)],payload=None,pins=pins)
    try:
        if importlib.metadata.version('wntr')!='1.5.0':return outcome('unavailable','runtime_incompatible','Pinned WNTR1.5.0 required')
    except importlib.metadata.PackageNotFoundError:return outcome('unavailable','runtime_missing','WNTR1.5.0 is not installed')
    native=out/'analysis'
    try:process=subprocess.run([sys.executable,'-m','bsa.epanet',str(paths['project']),'--out',str(native)],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=180)
    except OSError as exc:return outcome('unavailable','runtime_launch_failed',str(exc))
    except subprocess.TimeoutExpired as exc:return outcome('failed','provider_timeout',str(exc))
    (out/'provider.stdout.txt').write_text(process.stdout,encoding='utf-8');(out/'provider.stderr.txt').write_text(process.stderr,encoding='utf-8')
    (out/'process.json').write_text(json.dumps(dict(returncode=process.returncode)),encoding='utf-8')
    if process.returncode not in (0,2) or not (native/'water.json').is_file():return outcome('failed','analysis_execution_failed','Water calculation did not complete;inspect retained logs')
    try:
        saved=read_json(native/'water.json')
        if saved.get('engine_failure'):
            failure=saved['engine_failure'];log=(native/'worker.log').read_text(encoding='utf-8',errors='replace')
            code=failure['kind']
            if code=='application_control_block' and 'application control policy' not in log.lower():raise ValueError('Unsupported policy-block diagnostic')
            return outcome('failed',code,'Water worker did not produce verified hydraulic results;inspect analysis/worker.log')
        report,raw=checked_report(paths['project'],native)
        if process.returncode!=(0 if report['calculated_checks_pass'] else 2):raise ValueError('Water process/result status differs')
        library=native_library()
        if Path(raw['library']).resolve()!=library or digest(library)!=raw['library_sha256']:raise ValueError('Selected native EPANET library differs')
        pins[str(library)]=raw['library_sha256']
        payload=common(request,report,native)
    except (OSError,ValueError,KeyError,TypeError) as exc:return outcome('failed','provider_evidence_invalid',str(exc))
    return dict(status='completed',diagnostics=[],payload=payload,pins=pins)
