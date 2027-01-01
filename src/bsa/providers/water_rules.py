"""Execute water rules using the shared evidence contract."""
from ..provider_workflow import water_rules as EVIDENCE
from ..provider_workflow.water_rules import (
    ACCEPTANCE_SCOPE as ACCEPTANCE_SCOPE,
    CAPABILITY as CAPABILITY,
    DESCRIPTION as DESCRIPTION,
    PAYLOAD as PAYLOAD,
    external_inputs as external_inputs,
    validate_request as validate_request,
    verify_evidence as verify_evidence,
    verify_producer as verify_producer,
)


def execute(request, paths, runtime, out):
    from .. import water_rule_evidence as rules
    from ..provider_workflow.rule_run import assess
    return assess(EVIDENCE, rules, request, paths, runtime, out)
