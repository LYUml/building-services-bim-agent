"""Reconcile inputs, saved artifact bytes and the original plan before task checks."""

from pathlib import Path

from ..source_refs import file_hash as digest
from ..workflow_artifacts import required_selection, requirement_support, validate_selection
from ..workflow_methods import BIM_VERIFICATION, bim_method_paths
from ..workflow_sources import read_json
from .evidence import Evidence


def verify_hashes(evidence: Evidence) -> None:
    try:
        from .requirements import verify_report as verify_requirements

        verify_requirements(evidence.report, validate_plan=evidence.validate_plan)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        evidence.issues.append("requirements inventory invalid: " + str(exc))
    verify_file_hashes(evidence)


def verify_file_hashes(evidence: Evidence) -> None:
    """Compare the recorded bytes without assuming source or task identity."""
    root, report, issues = evidence.root, evidence.report, evidence.issues
    for name, expected in list(report["inputs"].items()) + list(report.get("runtime_inputs", {}).items()):
        path = Path(name)
        if not path.is_file() or digest(path) != expected:
            issues.append(f"input changed or missing: {name}")
    for name, expected in report["artifact_hashes"].items():
        path = (root / name).resolve()
        if not path.is_relative_to(root) or not path.is_file() or digest(path) != expected:
            issues.append(f"artifact changed or missing: {name}")


def _source_plan(evidence: Evidence, source_plan: dict) -> None:
    root, report = evidence.root, evidence.report
    if not isinstance(source_plan, dict) or set(source_plan) != {"path", "sha256"}:
        raise ValueError("Exact workflow source plan reference required")
    plan_path = Path(source_plan["path"]).resolve()
    if (
        source_plan["path"] != str(plan_path)
        or report["inputs"].get(str(plan_path)) != source_plan["sha256"]
        or digest(plan_path) != source_plan["sha256"]
    ):
        raise ValueError("Source plan identity differs")
    evidence.original_plan = original_plan = read_json(plan_path)
    if report.get("knowledge_input_ownership") is not None:
        from ..project_corpus.workflow import input_ownership, saved_ownership

        saved_ownership(report, original_plan)
        if report["knowledge_input_ownership"] != input_ownership(
            plan_path.parent, original_plan, report["inputs"]
        ):
            raise ValueError("Knowledge input ownership differs from original task source closure")
    selection = required_selection(original_plan["tasks"], report)
    if selection is not None:
        validate_selection(original_plan["tasks"], selection)
    evidence.declared = declared = {t["id"]: t for t in original_plan["tasks"]}
    if set(declared) != set(report["tasks"]):
        raise ValueError("Recorded task coverage differs from source plan")
    for task_id, original in declared.items():
        recorded = report["tasks"][task_id]
        if recorded["kind"] != original["kind"]:
            raise ValueError("Recorded task kind differs from source plan: " + task_id)
        if recorded.get("status") == "pass":
            for method in sorted(bim_method_paths(original)):
                if str(method) not in report["inputs"]:
                    raise ValueError(f"Missing BIM method for {task_id}: {method.name}")
        if original["kind"] == "duct_sheet" and recorded.get("writer", "builtin") != original.get(
            "writer", "builtin"
        ):
            raise ValueError("Recorded writer differs from source plan: " + task_id)
    rows = {row["id"]: row for row in report["requirements"]}
    for requirement in original_plan["requirements"]:
        row = rows[requirement["id"]]
        if row.get("supporting_tasks", []) != requirement.get("supporting_tasks", []) or row.get(
            "supporting_evidence", {}
        ) != requirement_support(requirement, report["tasks"], report["artifact_hashes"]):
            raise ValueError("Supporting requirement evidence differs from source: " + requirement["id"])
    if report.get("reuse") is not None or (root / "_reuse").exists():
        from .change_review import verify as verify_reuse_workflow

        verify_reuse_workflow(report.get("reuse"), plan_path, root, report["tasks"], report["inputs"], validate_plan=evidence.validate_plan)
    if any(t["kind"] in ("knowledge_index", "knowledge_query") for t in original_plan["tasks"]):
        from ..project_corpus.workflow import verify_outputs as verify_knowledge_outputs

        verify_knowledge_outputs(plan_path.parent, original_plan, root, report["tasks"], report["inputs"])
    if any(t["kind"] == "engineering_data" for t in original_plan["tasks"]):
        from ..project_data.workflow import verify_outputs as verify_data_outputs

        verify_data_outputs(plan_path.parent, original_plan, root, report["tasks"], report["inputs"])


def verify_identity(evidence: Evidence) -> None:
    root, report, issues = evidence.root, evidence.report, evidence.issues
    source_plan = report.get("source_plan")
    if "bim_verification" in report:
        if report["bim_verification"] != BIM_VERIFICATION:
            issues.append("Unsupported BIM verification method")
        elif not source_plan:
            issues.append("BIM verification requires the original workflow source plan")
    if source_plan:
        try:
            _source_plan(evidence, source_plan)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            issues.append("workflow source identity invalid: " + str(exc))
    else:
        issues.append("Workflow verification requires the original workflow source plan")
