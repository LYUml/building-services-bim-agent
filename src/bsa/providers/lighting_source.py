"""Execute lighting source using the shared evidence contract."""
import json
import subprocess
from ..lighting_audit import calculate as engine, runtime, report as reporter
from ..source_refs import file_hash
from ..provider_workflow import lighting_source as EVIDENCE
from ..provider_workflow.lighting_source import (
    ACCEPTANCE_SCOPE as ACCEPTANCE_SCOPE,
    CAPABILITY as CAPABILITY,
    DESCRIPTION as DESCRIPTION,
    PAYLOAD as PAYLOAD,
    ROLES as ROLES,
    common as common,
    external_inputs as external_inputs,
    methods as methods,
    sources as sources,
    validate_request as validate_request,
    verify_evidence as verify_evidence,
)


def execute(request,paths,host_runtime,out):
    pins=methods()
    try:
        try:_,_,external=runtime.configuration()
        except (ValueError,OSError,subprocess.SubprocessError) as exc:
            return dict(status='unavailable',diagnostics=[dict(code='lighting_reader_unavailable',message=str(exc))],payload=None,pins=pins)
        pins.update(external)
        project,_,hashes=sources(paths)
        folder=out/'analysis';folder.mkdir()
        summary,external=runtime.read_summary(paths['native_report'],project['summary_pages'],project['expected_header'],folder/'native')
        pins.update(external)
        data=engine.calculate(project,summary)
        for name,value in [('native-summary.json',summary),('audit.json',data)]:
            (folder/name).write_text(json.dumps(value,indent=2,allow_nan=False)+'\n',encoding='utf-8')
        (folder/'audit.html').write_text(reporter.render(data),encoding='utf-8')
        if any(file_hash(paths[role])!=sha for role,sha in hashes.items()):raise ValueError('Lighting source changed during audit')
        return dict(status='completed',diagnostics=[],payload=common(request,data,folder),pins=pins)
    except (ValueError,OSError,KeyError,TypeError,ArithmeticError,subprocess.SubprocessError) as exc:
        return dict(status='failed',diagnostics=[dict(code='lighting_source_audit_failed',message=str(exc))],payload=None,pins=pins)
