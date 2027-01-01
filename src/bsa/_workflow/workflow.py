"""Stable public API for source-linked workflows and the legacy module command."""

from .project_inputs import ProjectError
from .source_refs import file_hash as digest
from .workflow_artifacts import (
    IFC_ARTIFACTS,
    NETWORK_ARTIFACTS,
    ROUTE_MODEL_ARTIFACTS,
    requirement_support,
    screening_project,
    three_phase_locations,
)
from .workflow_bindings import (
    inventory_source_bindings,
    regulatory_source_bindings,
    three_phase_model_bindings,
    three_phase_rule_bindings,
)
from .workflow_execution import execute
from .workflow_sources import intake, local_path, passages, plan_documents, read_json
from .workflow_checks import validate_plan
from .workflow_verification import verify_legacy_bytes
from .workflow_checks import verify

__all__ = [
    "ProjectError",
    "digest",
    "IFC_ARTIFACTS",
    "NETWORK_ARTIFACTS",
    "ROUTE_MODEL_ARTIFACTS",
    "read_json",
    "passages",
    "intake",
    "local_path",
    "plan_documents",
    "regulatory_source_bindings",
    "inventory_source_bindings",
    "three_phase_rule_bindings",
    "three_phase_model_bindings",
    "validate_plan",
    "screening_project",
    "three_phase_locations",
    "requirement_support",
    "execute",
    "verify",
    "verify_legacy_bytes",
    "main",
]


def main():
    from .workflow_cli import main as run_cli

    return run_cli()


if __name__ == "__main__":
    raise SystemExit(main())
