"""Recheck saved providers evidence against its recorded status and source."""

from ..workflow_sources import read_json
from .evidence import Evidence


def verify_air_allocation(evidence: Evidence, name: str, task: dict) -> None:
    root = evidence.root
    report = evidence.report
    issues = evidence.issues
    if name in report.get("module_selection", {}).get("providers", {}):
        try:
            from ..module_air_allocation import verify as verify_allocation

            request_path = root / name / "request.json"
            if request_path.is_file():
                request = read_json(request_path)
                project = (request_path.parent / request["sources"]["project"]["path"]).resolve()
                selection = report["module_selection"]
                verify_allocation(
                    project,
                    root / name,
                    selection["providers"][name] in selection["disabled_providers"],
                    task["status"],
                )
        except (OSError, ValueError, KeyError, TypeError) as exc:
            issues.append("allocation module evidence invalid: " + name + ": " + str(exc))


def verify_rectangular_fan_operating_point(evidence: Evidence, name: str, task: dict) -> None:
    root = evidence.root
    issues = evidence.issues
    if (root / name / "fan.json").is_file():
        try:
            if "module_parent" in read_json(root / name / "fan.json"):
                from ..module_fan import verify as verify_module_fan

                verify_module_fan(root / name)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            issues.append("module fan evidence invalid: " + name + ": " + str(exc))


def verify_module_electrical_native(evidence: Evidence, name: str, task: dict) -> None:
    root = evidence.root
    issues = evidence.issues
    if (root / name / "electrical-native.json").is_file() or task["status"] == "pass":
        try:
            from ..module_electrical_native import verify as verify_native_electrical

            verify_native_electrical(root / name)
            if task["status"] != "pass":
                raise ValueError("Native electrical task status contradicts retained result")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            issues.append("module electrical native evidence invalid: " + name + ": " + str(exc))


def verify_module_electrical_rules(evidence: Evidence, name: str, task: dict) -> None:
    root = evidence.root
    issues = evidence.issues
    if (
        (root / name / "electrical-module-rules.json").is_file()
        or (root / name / "provider/result.json").is_file()
        or task["status"] == "pass"
    ):
        try:
            from ..module_electrical_rules import verify as verify_electrical_rules

            rule = verify_electrical_rules(root / name)
            if task["status"] != rule["status"]:
                raise ValueError("Workflow electrical rule status contradicts retained result")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            issues.append("module electrical rule evidence invalid: " + name + ": " + str(exc))


def verify_module_water_rules(evidence: Evidence, name: str, task: dict) -> None:
    root = evidence.root
    issues = evidence.issues
    if (
        (root / name / "module-water-rules.json").is_file()
        or (root / name / "provider/result.json").is_file()
        or task["status"] == "pass"
    ):
        try:
            from ..module_water_rules import verify as verify_water_rules

            rule = verify_water_rules(root / name)
            if task["status"] != rule["status"]:
                raise ValueError("Workflow water rule status contradicts retained result")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            issues.append("module water rule evidence invalid: " + name + ": " + str(exc))


def verify_module_thermal_project(evidence: Evidence, name: str, task: dict) -> None:
    root = evidence.root
    issues = evidence.issues
    if (root / name / "inheritance.json").is_file():
        try:
            from ..module_thermal import verify as verify_thermal

            verify_thermal(root / name)
        except (OSError, ValueError) as exc:
            issues.append("thermal inheritance evidence invalid: " + name + ": " + str(exc))


def verify_module_results(evidence: Evidence, name: str, task: dict) -> None:
    root = evidence.root
    issues = evidence.issues
    for module_result in (root / name / "result.json", root / name / "exchange/result.json"):
        if not module_result.is_file():
            continue
        try:
            from ..modules import verify_result

            verify_result(module_result)
        except (OSError, ValueError) as exc:
            issues.append("module evidence invalid: " + name + ": " + str(exc))
