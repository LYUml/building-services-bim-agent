"""Recheck saved providers evidence against its recorded status and source."""

from pathlib import Path

from ..project_inputs import load_json, same_json
from ..workflow_artifacts import check_allocation_selection, inherited_sources, result_path, verify_selected_result
from ..workflow_sources import local_path, read_json
from .evidence import Evidence


def verify_registry(evidence: Evidence) -> None:
    """Validate host choices once, including providers disabled before dispatch."""
    selection = evidence.report.get("module_selection")
    if not selection or not evidence.declared:
        return
    from ..provider_workflow import get_provider

    try:
        for provider in [*selection["providers"].values(), *selection["disabled_providers"]]:
            get_provider(provider)
    except ValueError as exc:
        evidence.issues.append("Invalid provider selection: " + str(exc))


def verify_air_allocation(evidence: Evidence, name: str, task: dict) -> None:
    root = evidence.root
    report = evidence.report
    issues = evidence.issues
    selected = report.get("module_selection")
    enabled = isinstance(selected, dict) and isinstance(selected.get("providers"), dict) and name in selected["providers"]
    try:
        check_allocation_selection(root / name, enabled)
    except ValueError as exc:
        issues.append(str(exc) + ": " + name)
    if enabled:
        try:
            from ..module_air_allocation import verify as verify_allocation

            request_path = root / name / "request.json"
            if not request_path.is_file() and task["status"] == "pass":
                raise ValueError("Passing allocation lacks its module request")
            if request_path.is_file():
                if name in evidence.declared:
                    project = local_path(Path(report["source_plan"]["path"]).parent, evidence.declared[name]["project"])
                else:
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
    declared = evidence.declared.get(name, {})
    parent = evidence.declared.get(declared.get("depends_on"), {})
    inherited = parent.get("kind") == "module_analysis"
    path = evidence.root / name / "fan.json"
    try:
        if not path.is_file():
            if inherited and task["status"] == "pass":
                raise ValueError("Passing module fan lacks its result")
            return
        if not inherited and "module_parent" not in read_json(path):
            return
        from ..module_fan import verify as verify_module_fan

        fan = verify_module_fan(path.parent)
        if declared:
            if not inherited or evidence.report["tasks"][parent["id"]]["status"] != "pass":
                raise ValueError("Fan requires its declared passing air budget")
            base = Path(evidence.report["source_plan"]["path"]).parent
            if (Path(fan["module_parent"]["path"]) != result_path(evidence.root, parent).resolve()
                    or Path(fan["module_curve"]["path"]) != local_path(base, declared["curve"])):
                raise ValueError("Fan budget or curve differs from the declared source task")
            if task["status"] != ("pass" if fan["calculated_checks_pass"] else "fail"):
                raise ValueError("Workflow fan status contradicts retained/replayed result")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        evidence.issues.append("module fan evidence invalid: " + name + ": " + str(exc))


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
    declared = evidence.declared.get(name)
    if declared and task["status"] == "pass" and not result_path(root, declared).is_file():
        issues.append("Passing module lacks its result: " + name)
    for module_result in (root / name / "result.json", root / name / "exchange/result.json"):
        if not module_result.is_file():
            continue
        try:
            from ..provider_workflow import verify_result

            result = verify_result(module_result, validate_plan=evidence.validate_plan)
            if declared:
                key = module_result.relative_to(root).as_posix()
                if key not in evidence.report["artifact_hashes"]:
                    raise ValueError("Missing module result in artifact inventory")
                verify_selected_result(declared, evidence.report["module_selection"], result, task["status"])
                base = Path(evidence.report["source_plan"]["path"]).parent
                request = local_path(base, declared["request"])
                if declared.get("depends_on"):
                    producer = evidence.declared[declared["depends_on"]]
                    authored = (verify_result(result_path(root, producer))
                                if producer["kind"] == "module_authoring" else None)
                    request, expected = inherited_sources(declared, producer, request, root, authored)
                    if not same_json(load_json(request), expected):
                        raise ValueError("Materialized module request differs from saved producer")
                if (module_result.resolve() != result_path(root, declared).resolve()
                        or Path(result["request"]["path"]) != request):
                    raise ValueError("Producer request differs from the declared source task")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            issues.append("module evidence invalid: " + name + ": " + str(exc))
