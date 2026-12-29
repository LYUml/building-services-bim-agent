"""Recheck saved simulation evidence against its recorded status and source."""

from pathlib import Path

from ..engine import ProjectError
from ..source_refs import file_hash as digest
from ..workflow_sources import local_path, read_json
from .evidence import Evidence


def verify_fds_temperature(evidence: Evidence, name: str, task: dict) -> None:
    root = evidence.root
    report = evidence.report
    issues = evidence.issues
    source_plan = evidence.report.get("source_plan")
    declared = evidence.declared
    receipt = (
        root / name / ("report.json" if task["kind"] == "fds_temperature_probe" else "probe-review.json")
    )
    if task["status"] == "pass" or receipt.is_file():
        try:
            from .. import fds_temperature

            original = declared[name]
            if not receipt.resolve().is_relative_to(root):
                raise ProjectError("FDS receipt escapes the workflow run")
            source_root = Path(source_plan["path"]).resolve().parent
            if task["kind"] == "fds_temperature_probe":
                checked = fds_temperature.verify(receipt.parent)
                expected_paths = fds_temperature.evidence_paths(receipt.parent)
                if any(
                    path.relative_to(root).as_posix() not in report["artifact_hashes"]
                    for path in expected_paths
                ):
                    raise ProjectError("FDS execution lacks workflow artifact pins")
                if digest(local_path(source_root, original["source"])) != checked["input_sha256"]:
                    raise ProjectError("FDS result differs from the plan input")
                if checked["release_sha256"] not in report.get("runtime_inputs", {}).values():
                    raise ProjectError("FDS execution lacks the pinned host release")
            else:
                probe = local_path(source_root, original["report"]).parent
                checked = fds_temperature.verify(probe)
                if any(str(path) not in report["inputs"] for path in fds_temperature.evidence_paths(probe)):
                    raise ProjectError("FDS review lacks workflow input pins")
                if checked != read_json(receipt):
                    raise ProjectError("FDS review receipt differs from its source evidence")
            expected_status, _ = fds_temperature.review_status(checked, original.get("check"))
            if task["status"] != expected_status:
                raise ProjectError("FDS task status differs from reconstructed evidence")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            issues.append("FDS evidence invalid: " + name + ": " + str(exc))
