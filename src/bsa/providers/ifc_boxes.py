"""Native IFC provider for the common box-space contract;no MOOSAS runtime needed."""
from bsa import module_source
import json
from pathlib import Path
import subprocess
import sys
from ..source_refs import file_hash as digest
from ..spatial_results import ifc_boxes as EVIDENCE
from ..spatial_results.ifc_boxes import (
    CAPABILITY, PAYLOAD, DESCRIPTION, validate_request, verify_evidence,
)
from ..workspace import ROOT


def execute(request,paths,runtime,out):
    script=ROOT/'scripts/ifc_box_exchange.py'
    methods=[script,ROOT/'scripts/moosas_space_exchange.py',ROOT/'scripts/probe_moosas_ifc.py',
        *(module_source(name) for name in ('thermal_binding.py','thermal_geometry.py','annual_energy.py','box_geometry.py'))]
    pins={str(p):digest(p) for p in methods}
    def outcome(status,code,message):return dict(status=status,diagnostics=[dict(code=code,message=message)],payload=None,pins=pins)
    frame=out/'coordinate-frame.json';frame.write_text(json.dumps(request['coordinate_frame']),encoding='utf-8')
    report=out/'native-exchange.json'
    command=[sys.executable,str(script),'--ifc',str(paths['ifc']),'--binding',str(paths['binding']),'--frame',str(frame),'--out',str(report)]
    try:process=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=180)
    except OSError as exc:return outcome('unavailable','runtime_launch_failed',str(exc))
    except subprocess.TimeoutExpired as exc:return outcome('failed','provider_timeout',str(exc))
    (out/'provider.stdout.txt').write_text(process.stdout,encoding='utf-8');(out/'provider.stderr.txt').write_text(process.stderr,encoding='utf-8')
    (out/'process.json').write_text(json.dumps(dict(returncode=process.returncode)),encoding='utf-8')
    if process.returncode!=0:return outcome('failed','native_exchange_failed','Native IFC exchange failed;inspect retained provider logs')
    try:
        result=json.loads(report.read_text(encoding='utf-8'))
        if result['geometry']['ifc_sha256']!=digest(paths['ifc']) or result['geometry']['complete_space_coverage'] is not True:raise ValueError('Native source coverage differs')
        payload=result['payload']
    except (OSError,ValueError,KeyError) as exc:return outcome('failed','provider_evidence_invalid',str(exc))
    return dict(status='completed',diagnostics=[],payload=payload,pins=pins)
