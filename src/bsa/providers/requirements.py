"""Execute requirements using the shared evidence contract."""
from ..provider_workflow import requirements as EVIDENCE
from ..provider_workflow.requirements import (
    ACCEPTANCE_SCOPE as ACCEPTANCE_SCOPE,
    CAPABILITY as CAPABILITY,
    DESCRIPTION as DESCRIPTION,
    PAYLOAD as PAYLOAD,
    validate_request as validate_request,
)


def inventory(request, plan_path):
    from ..workflow_checks import validate_plan
    return EVIDENCE.inventory(request, plan_path, validate_plan=validate_plan)


def execute(request,paths,runtime,out):
    from ..workflow_checks import validate_plan
    return _execute(request, paths, validate_plan=validate_plan)


def _execute(request, paths, *, validate_plan):
    try:payload,pins=EVIDENCE.inventory(request,paths['plan'],validate_plan=validate_plan)
    except (ValueError,OSError,KeyError) as exc:
        return dict(status='failed',diagnostics=[dict(code='requirements_source_invalid',message=str(exc))],payload=None,pins={})
    return dict(status='completed',diagnostics=[],payload=payload,pins=pins)


def verify_evidence(result, result_path):
    from ..workflow_checks import validate_plan
    return EVIDENCE.verify_evidence(result, result_path, validate_plan=validate_plan)


class BoundInventory(EVIDENCE.BoundInventory):
    def execute(self, request, paths, runtime, out):
        return _execute(request, paths, validate_plan=self.validate_plan)
