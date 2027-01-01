"""Execute electrical circuits using the shared evidence contract."""
from bsa import module_source
import importlib.metadata
from ..source_refs import file_hash as digest
from ..module_contract import read_json
from ..provider_workflow import electrical_circuits as EVIDENCE
from ..provider_workflow.electrical_circuits import (
    ACCEPTANCE_SCOPE as ACCEPTANCE_SCOPE,
    CAPABILITY as CAPABILITY,
    DESCRIPTION as DESCRIPTION,
    METHODS as METHODS,
    PAYLOAD as PAYLOAD,
    ROOT as ROOT,
    UnsupportedElectricalSemantics as UnsupportedElectricalSemantics,
    common as common,
    validate_project as validate_project,
    validate_request as validate_request,
    verify_evidence as verify_evidence,
    verify_schematic as verify_schematic,
)


def execute(request,paths,runtime,out):
    from ..electrical_project import run
    pins={str(module_source(n)):digest(module_source(n)) for n in METHODS}
    def failed(status,code,message):return dict(status=status,diagnostics=[dict(code=code,message=message)],payload=None,pins=pins)
    try:
        if importlib.metadata.version('ezdxf')!='1.4.5':return failed('unavailable','runtime_incompatible','Pinned ezdxf1.4.5 required')
    except importlib.metadata.PackageNotFoundError:return failed('unavailable','runtime_missing','Pinned ezdxf1.4.5 not installed')
    try:
        project=validate_project(read_json(paths['project']));report=run(paths['project'],out/'analysis');verify_schematic(project,out/'analysis/devices.dxf');payload=common(request,project,report,out/'analysis')
    except UnsupportedElectricalSemantics as exc:return failed('failed','unsupported_source_semantics',str(exc))
    except (ValueError,OSError,KeyError) as exc:return failed('failed','electrical_analysis_failed',str(exc))
    return dict(status='completed',diagnostics=[],payload=payload,pins=pins)
