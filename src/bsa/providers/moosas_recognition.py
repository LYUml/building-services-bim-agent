"""Source-checked polygonal spaces from the pinned isolated MOOSAS transform."""
from pathlib import Path
import subprocess
import sys
from ..source_refs import file_hash as digest
from ..module_contract import read_json
from ..workspace import allowed
from ..spatial_results import moosas_recognition as EVIDENCE
from ..spatial_results.moosas_recognition import (
    PIN, CAPABILITY, PAYLOAD, DESCRIPTION, ACCEPTANCE_SCOPE,
    validate_request, projection, verify_evidence,
)
from ..workspace import ROOT


def execute(request,paths,runtime,out):
    pins={}
    def failed(status,code,message):return dict(status=status,diagnostics=[dict(code=code,message=message)],payload=None,pins=pins)
    from .. import module_source
    for p in (module_source(name) for name in ('spatial_recognition_check.py','ifc_space_surfaces.py','solid_clash.py')):
        pins[str(p)]=digest(p)
    if any(not allowed(p) for p in paths.values()) or not allowed(out):
        return failed('unavailable','runtime_incompatible','Select project geometry and output')
    command = [sys.executable, '-X', 'utf8', '-m', 'bsa.room_recognition',
               str(paths['geometry']), str(out/'recognition')]
    if runtime.get('upstream') or runtime.get('deps'):
        if not runtime.get('upstream') or not runtime.get('deps'):
            return failed('unavailable','runtime_missing','An external comparison requires both upstream and deps')
        upstream,deps=(Path(runtime[k]).resolve() for k in ('upstream','deps'))
        if any(not p.is_relative_to(ROOT) or not p.is_dir() for p in (upstream,deps)):
            return failed('unavailable','runtime_incompatible','The comparison requires repository-local runtime directories')
        for p in (ROOT/'scripts/probe_moosas_transform.py', ROOT/'scripts/probe_moosas_ifc.py'):
            pins[str(p)] = digest(p)
        command=[sys.executable,'-X','utf8',str(ROOT/'scripts/probe_moosas_transform.py'),'--source',str(paths['geometry']),'--upstream',str(upstream),'--deps',str(deps),'--out',str(out/'recognition'),'--empty-catalogue','--point-grid-m','1e-9']
    try:
        process=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=60)
    except OSError as exc:return failed('unavailable','runtime_launch_failed',str(exc))
    except subprocess.TimeoutExpired as exc:return failed('failed','recognition_timeout',str(exc))
    (out/'stdout.txt').write_text(process.stdout,encoding='utf-8');(out/'stderr.txt').write_text(process.stderr,encoding='utf-8')
    report_path=out/'recognition/probe.json'
    if report_path.is_file():
        report=read_json(report_path);pins.update(report['inputs'])
    if process.returncode!=0:return failed('failed','recognition_failed','Inspect retained isolated recognition logs')
    if not report_path.is_file():return failed('failed','recognition_failed','Worker returned no retained geometry report')
    try:
        if report['inputs'].get(str(paths['geometry']))!=digest(paths['geometry']):raise ValueError('Recognized geometry source identity differs')
        payload=projection(request,paths,report)
    except ImportError as exc:return failed('unavailable','native_source_runtime_unavailable',str(exc))
    except (ValueError,OSError,KeyError,TypeError,RuntimeError) as exc:return failed('failed','recognition_evidence_invalid',str(exc))
    return dict(status='completed',diagnostics=[],payload=payload,pins=pins)
