"""Bind requirements evidence with full source plan and reuse checks."""
from .workflow_checks import validate_plan
from .workflow_verification import requirements


def bind(plan, result_path):
    return requirements.bind(plan, result_path, validate_plan=validate_plan)


def verify_report(report, plan=None):
    return requirements.verify_report(report, plan, validate_plan=validate_plan)
