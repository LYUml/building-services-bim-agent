"""Public provider for the same classified allocation used by workflow tasks."""
from .. import classified_allocation as EVIDENCE
from ..classified_allocation import (
    ACCEPTANCE_SCOPE, CAPABILITY, DESCRIPTION, PAYLOAD, ROOT, common, execute,
    methods, sources, validate_request, verify_evidence,
)
