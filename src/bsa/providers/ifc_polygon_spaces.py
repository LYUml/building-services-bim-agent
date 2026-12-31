"""Native IFC polygon-space provider with no MOOSAS transform/runtime dependency."""
from bsa import module_source
import json
from ..source_refs import file_hash as digest
from ..spatial_results import ifc_polygon_spaces as EVIDENCE
from ..spatial_results.ifc_polygon_spaces import (
    CAPABILITY, PAYLOAD, DESCRIPTION, ACCEPTANCE_SCOPE, validate_request,
    calculate, verify_evidence,
)


def execute(request,paths,runtime,out):
    pins={str(module_source(p)):digest(module_source(p)) for p in ('ifc_space_surfaces.py','solid_clash.py')}
    try:report=calculate(request,paths)
    except ImportError as exc:return dict(status='unavailable',diagnostics=[dict(code='native_runtime_unavailable',message=str(exc))],payload=None,pins=pins)
    except (ValueError,OSError,KeyError,TypeError,RuntimeError) as exc:return dict(status='failed',diagnostics=[dict(code='native_polygon_space_failed',message=str(exc))],payload=None,pins=pins)
    (out/'native-space-audit.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    return dict(status='completed',diagnostics=[],payload=report['payload'],pins=pins)
