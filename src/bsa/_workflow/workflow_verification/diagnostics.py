"""Recheck saved diagnostics evidence against its recorded status and source."""

import json
from pathlib import Path

from ..engine import ProjectError
from ..workflow_sources import local_path, read_json
from .evidence import Evidence


def verify_revit_inventory_check(evidence: Evidence, name: str, task: dict) -> None:
    root = evidence.root
    report = evidence.report
    issues = evidence.issues
    source_plan = evidence.report.get("source_plan")
    declared = evidence.declared
    original_plan = evidence.original_plan
    diagnosis = root / name / "diagnosis.json"
    original = declared.get(name)
    if diagnosis.is_file() or original is not None:
        try:
            from ..input_issues import blockers
            from ..revit_connectivity import reconstruct

            original = declared[name]
            blocked = blockers(original_plan, name) or any(
                report["tasks"][gate]["status"] != "pass" for gate in original.get("requires_pass", [])
            )
            if blocked:
                if diagnosis.exists():
                    raise ProjectError("Blocked Revit task has a diagnosis")
                return
            plan_root = Path(source_plan["path"]).resolve().parent
            inputs = {
                key: local_path(plan_root, original[key])
                for key in ("inventory", "model", "expected_connections", "automation_receipt")
                if key in original
            }
            if any(str(path) not in report["inputs"] for path in inputs.values()):
                raise ProjectError("Revit diagnosis lacks input pins")
            try:
                checked = reconstruct(**inputs, tolerance_m=original["tolerance_m"])
            except (OSError, ValueError, KeyError, TypeError):
                if task["status"] == "fail" and not diagnosis.exists():
                    return
                raise
            if (
                not diagnosis.resolve().is_relative_to(root)
                or not diagnosis.is_file()
                or diagnosis.relative_to(root).as_posix() not in report["artifact_hashes"]
            ):
                raise ProjectError("Revit diagnosis is missing or lacks an artifact pin")
            if (
                json.loads(json.dumps(checked)) != read_json(diagnosis)
                or checked["diagnostic_status"] != task["status"]
            ):
                raise ProjectError("Revit diagnosis differs from reconstructed evidence")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            issues.append("Revit inventory evidence invalid: " + name + ": " + str(exc))


def verify_ifc_port_gap_review(evidence: Evidence, name: str, task: dict) -> None:
    root = evidence.root
    report = evidence.report
    issues = evidence.issues
    source_plan = evidence.report.get("source_plan")
    declared = evidence.declared
    receipt = root / name / "port-review.json"
    if task["status"] == "pass" or receipt.is_file():
        try:
            from ..ifc_port_inventory import inventory as ifc_port_inventory
            from ..ifc_port_inventory import review_status as ifc_review_status

            original = declared[name]
            plan_root = Path(source_plan["path"]).resolve().parent
            source = local_path(plan_root, original["source"])
            baseline = local_path(plan_root, original["baseline"]) if "baseline" in original else None
            alignment = local_path(plan_root, original["alignment"]) if "alignment" in original else None
            if (
                str(source) not in report["inputs"]
                or not receipt.resolve().is_relative_to(root)
                or (baseline is not None and str(baseline) not in report["inputs"])
                or (alignment is not None and str(alignment) not in report["inputs"])
                or receipt.relative_to(root).as_posix() not in report["artifact_hashes"]
            ):
                raise ProjectError("IFC port review lacks source or artifact pins")
            checked = ifc_port_inventory(
                source,
                original["tolerance_m"],
                baseline=baseline,
                max_port_shift_m=original.get("max_port_shift_m"),
                alignment=alignment,
            )
            expected, _ = ifc_review_status(checked)
            if original.get("export_bcf"):
                from ..ifc_port_bcf import verify as verify_port_bcf

                archive = receipt.parent / "port-issues.bcf"
                if (
                    not archive.resolve().is_relative_to(root)
                    or archive.relative_to(root).as_posix() not in report["artifact_hashes"]
                ):
                    raise ProjectError("IFC port BCF evidence lacks workflow artifact pins")
                checked["bcf"] = verify_port_bcf(checked, archive)
            if checked != read_json(receipt) or expected != task["status"]:
                raise ProjectError("IFC port review differs from reconstructed evidence")
        except (OSError, ValueError, KeyError, TypeError, ImportError) as exc:
            issues.append("IFC port gap evidence invalid: " + name + ": " + str(exc))
