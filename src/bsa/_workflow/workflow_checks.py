"""Compose recursive verification of source workflows and change-reuse plans."""
from .workflow_validation import validate
from .workflow_verification import review


def validate_plan(path):
    return validate(path, verify_workflow=verify)


def verify(run_directory):
    return review(run_directory, validate_plan=validate_plan)
