"""Verify a saved run. Integrity does not imply engineering acceptance."""

from types import MappingProxyType

from ..workflow_sources import read_json
from . import contextual, diagnostics, drawings, providers, simulation, spatial
from .evidence import Evidence
from .identity import verify_file_hashes, verify_hashes, verify_identity

# Every task has identity and file checks. Some also need a specialized
# replay or receipt check, without starting any native host.
REVIEWERS = MappingProxyType(
    {
        "knowledge_index": contextual.verify_knowledge,
        "knowledge_query": contextual.verify_knowledge,
        "engineering_data": contextual.verify_engineering_data,
        "revit_inventory_check": diagnostics.verify_revit_inventory_check,
        "ifc_port_gap_review": diagnostics.verify_ifc_port_gap_review,
        "fds_temperature_probe": simulation.verify_fds_temperature,
        "fds_temperature_review": simulation.verify_fds_temperature,
        "drawing_document": drawings.verify_drawing_document,
        "air_allocation": providers.verify_air_allocation,
        "rectangular_fan_operating_point": providers.verify_rectangular_fan_operating_point,
        "module_electrical_native": providers.verify_module_electrical_native,
        "module_electrical_rules": providers.verify_module_electrical_rules,
        "module_water_rules": providers.verify_module_water_rules,
        "spatial_terminal_ifc": spatial.verify_terminal_model,
        "spatial_terminal_inlets": spatial.verify_terminal_model,
        "spatial_terminal_stubs": spatial.verify_terminal_model,
        "spatial_terminal_coordination": spatial.verify_terminal_model,
        "spatial_terminal_native": spatial.verify_spatial_terminal_native,
        "spatial_terminal_drawing": spatial.verify_spatial_terminal_drawing,
        "spatial_terminal_performance": spatial.verify_spatial_terminal_performance,
        "spatial_air_allocation": spatial.verify_spatial_air_allocation,
        "spatial_air_balance": spatial.verify_spatial_air_balance,
        "spatial_lighting_rules": spatial.verify_spatial_lighting_rules,
        "module_thermal_project": providers.verify_module_thermal_project,
        "module_exchange": providers.verify_module_results,
        "module_authoring": providers.verify_module_results,
        "module_analysis": providers.verify_module_results,
    }
)


def verify_legacy_bytes(run_directory):
    """Read historical file hashes only. No workflow or delivery verdict is issued."""
    root = run_directory.resolve()
    report = read_json(root / "workflow.json")
    if "source_plan" in report or not (report.get("inputs") or report.get("artifact_hashes")):
        raise ValueError("Expected a historical receipt without a source plan and with recorded hashes")
    evidence = Evidence(root, report)
    verify_file_hashes(evidence)
    return dict(
        bytes_match=not evidence.issues,
        issues=evidence.issues,
        design_accepted=False,
        scope="Historical input and artifact bytes only. Source plan and workflow integrity unverified.",
    )


def review(run_directory, *, validate_plan):
    root = run_directory.resolve()
    report = read_json(root / "workflow.json")
    evidence = Evidence(root, report, validate_plan=validate_plan)
    verify_hashes(evidence)
    verify_identity(evidence)
    providers.verify_registry(evidence)
    for name, task in report["tasks"].items():
        reviewer = REVIEWERS.get(task["kind"])
        if reviewer is not None:
            reviewer(evidence, name, task)
        # A changed recorded kind must never bypass the original writer's receipt.
        if evidence.declared.get(name, task).get("kind") == "duct_sheet":
            drawings.verify_duct_writer(evidence, name, task)
    issues = evidence.issues
    return dict(
        integrity_pass=not issues,
        issues=issues,
        design_accepted=False,
        scope="Recorded inputs and task artifact bytes only; no semantic or engineering acceptance",
    )
