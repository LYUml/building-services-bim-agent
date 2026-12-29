"""Recheck saved drawings evidence against its recorded status and source."""

from pathlib import Path

from ..workflow_sources import local_path
from .evidence import Evidence


def verify_drawing_document(evidence: Evidence, name: str, task: dict) -> None:
    root = evidence.root
    issues = evidence.issues
    source_plan = evidence.report.get("source_plan")
    declared = evidence.declared
    from ..drawing_access import RECEIPTS

    if task["status"] == "pass" or any((root / name / r).is_file() for r in RECEIPTS):
        try:
            from ..drawing_access import inspect as inspect_drawing

            original = declared.get(name)
            if original is None:
                raise ValueError("General drawing requires exact source plan identity")
            checked = inspect_drawing(
                local_path(Path(source_plan["path"]).resolve().parent, original["project"]), root / name
            )
            if not checked["native_reopen_pass"] or not checked["integrity_pass"] or task["status"] != "pass":
                raise ValueError("General drawing status contradicts native result")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            issues.append("general drawing evidence invalid: " + name + ": " + str(exc))


def verify_duct_writer(evidence: Evidence, name: str, task: dict) -> None:
    root = evidence.root
    issues = evidence.issues
    declared = evidence.declared
    if declared.get(name, task).get("writer") == "uc4n" and (
        task["status"] == "pass" or (root / name / "workflow-binding.json").is_file()
    ):
        try:
            from ..duct_sheet_provider import verify as verify_duct_provider

            verify_duct_provider(root / name)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            issues.append("upstream duct writer evidence invalid: " + name + ": " + str(exc))
