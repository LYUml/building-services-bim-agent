"""Thin provider for the existing rectangular air-tree budget and pinned fluids."""
from bsa import module_source
import importlib.metadata
import json
from pathlib import Path
import subprocess
import sys
from ..source_refs import file_hash as digest
from .. import air_budget_evidence
from ..air_budget_evidence import verify_evidence as verify_evidence

ROOT=Path(__file__).resolve().parents[3]
EVIDENCE_METHODS = air_budget_evidence.METHODS
CAPABILITY='analysis.air.rectangular-tree'
PAYLOAD='bsa.air-budget/1'
DESCRIPTION=dict(id='fluids.rectangular-air-budget',version='1.3.1',license='MIT')
ACCEPTANCE_SCOPE='Prescribed level constant-density rectangular air-tree budget only;source applicability,K,fan selection,physical geometry,regulations and full design acceptance remain separate'


def validate_request(request):
    if request['capability']!=CAPABILITY or set(request['sources'])!={'project'}:raise ValueError('Rectangular air budget requires exact project source and supported capability')


def execute(request,paths,runtime,out):
    pins = {str(module_source(n)): digest(module_source(n)) for n in EVIDENCE_METHODS}
    def outcome(status,code,message):return dict(status=status,diagnostics=[dict(code=code,message=message)],payload=None,pins=pins)
    try:
        if importlib.metadata.version('fluids')!='1.3.1':return outcome('unavailable','runtime_incompatible','Pinned fluids1.3.1 required')
    except importlib.metadata.PackageNotFoundError:return outcome('unavailable','runtime_missing','fluids1.3.1 is not installed')
    native=out/'analysis'
    try:process=subprocess.run([sys.executable,'-m','bsa.rectangular_network',str(paths['project']),'--out',str(native)],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=180)
    except OSError as exc:return outcome('unavailable','runtime_launch_failed',str(exc))
    except subprocess.TimeoutExpired as exc:return outcome('failed','provider_timeout',str(exc))
    (out/'provider.stdout.txt').write_text(process.stdout,encoding='utf-8');(out/'provider.stderr.txt').write_text(process.stderr,encoding='utf-8')
    (out/'process.json').write_text(json.dumps(dict(returncode=process.returncode)),encoding='utf-8')
    if process.returncode not in (0,2) or not (native/'network.json').is_file():return outcome('failed','analysis_execution_failed','Budget calculation did not complete;inspect retained logs')
    try:
        report=json.loads((native/'network.json').read_text(encoding='utf-8'))
        manifest=json.loads((native/'manifest.json').read_text(encoding='utf-8'))
        if report['fluids_version']!='1.3.1' or report['input_sha256']!=digest(paths['project']) or report['geometry_bound'] is not False or not report['calculated_checks'] or report['calculated_checks_pass']!=all(report['calculated_checks'].values()):raise ValueError('Budget source/calculation evidence differs')
        if process.returncode!=(0 if report['calculated_checks_pass'] else 2) or manifest['input_sha256']!=digest(paths['project']) or manifest['input_unchanged'] is not True:raise ValueError('Budget completion/result correspondence differs')
        for name,sha in manifest['artifacts'].items():
            path=(native/name).resolve()
            if not path.is_relative_to(native) or digest(path)!=sha:raise ValueError('Budget artifact evidence differs')
        payload = air_budget_evidence.payload(request, report, out, bound=False)
    except (OSError,ValueError,KeyError) as exc:return outcome('failed','provider_evidence_invalid',str(exc))
    return dict(status='completed',diagnostics=[],payload=payload,pins=pins)
