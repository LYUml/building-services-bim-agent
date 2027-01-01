"""Execute electrical rules using the shared evidence contract."""
from ..provider_workflow import electrical_rules as EVIDENCE
from ..provider_workflow.electrical_rules import (
    ACCEPTANCE_SCOPE as ACCEPTANCE_SCOPE,
    CAPABILITY as CAPABILITY,
    DESCRIPTION as DESCRIPTION,
    PAYLOAD as PAYLOAD,
    validate_request as validate_request,
    verify_evidence as verify_evidence,
    verify_producer as verify_producer,
)


def execute(request, paths, runtime, out):
    from .. import electrical_rule_evidence as rules
    from ..provider_workflow.rule_run import assess
    return assess(EVIDENCE, rules, request, paths, runtime, out)
