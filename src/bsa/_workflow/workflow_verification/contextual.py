"""Recheck saved contextual evidence against its recorded status and source."""

from .evidence import Evidence


def verify_knowledge(evidence: Evidence, name: str, task: dict) -> None:
    issues = evidence.issues
    source_plan = evidence.report.get("source_plan")
    if not source_plan:
        issues.append("knowledge output requires exact original workflow source identity: " + name)


def verify_engineering_data(evidence: Evidence, name: str, task: dict) -> None:
    issues = evidence.issues
    source_plan = evidence.report.get("source_plan")
    if not source_plan:
        issues.append("common data requires explicit original workflow/project context: " + name)
