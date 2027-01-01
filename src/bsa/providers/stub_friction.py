"""Execute stub friction using the shared evidence contract."""
import importlib.metadata
from pathlib import Path
from ..source_refs import file_hash as digest
from ..provider_workflow import stub_friction as EVIDENCE
from ..provider_workflow.stub_friction import (
    ACCEPTANCE_SCOPE as ACCEPTANCE_SCOPE,
    CAPABILITY as CAPABILITY,
    DESCRIPTION as DESCRIPTION,
    PAYLOAD as PAYLOAD,
    common as common,
    external_inputs as external_inputs,
    validate_request as validate_request,
    verify_evidence as verify_evidence,
)


def execute(request,paths,runtime,out):
    pins={}
    def failed(status,code,message):return dict(status=status,diagnostics=[dict(code=code,message=message)],payload=None,pins=pins)
    try:
        if importlib.metadata.version('fluids')!='1.3.1':return failed('unavailable','runtime_incompatible','Pinned fluids1.3.1 required')
    except importlib.metadata.PackageNotFoundError:return failed('unavailable','runtime_missing','Pinned fluids1.3.1 not installed')
    try:
        from .. import spatial_stub_friction as engine
        pins[str(Path(engine.__file__).resolve())]=digest(Path(engine.__file__))
        report=engine.run(paths['stubs'],paths['basis'],out/'analysis');pins.update(report['inputs']);payload=common(request,report,out/'analysis')
    except (OSError,ValueError,KeyError,TypeError,ImportError) as exc:return failed('failed','native_friction_analysis_failed',str(exc))
    return dict(status='completed',diagnostics=[],payload=payload,pins=pins)
