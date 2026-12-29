"""Recheck saved spatial evidence against its recorded status and source."""

from .evidence import Evidence


def verify_terminal_model(evidence: Evidence, name: str, task: dict) -> None:
    root = evidence.root
    issues = evidence.issues
    filename = {
        "spatial_terminal_ifc": "terminal-ifc.json",
        "spatial_terminal_inlets": "terminal-inlets.json",
        "spatial_terminal_stubs": "terminal-stubs.json",
        "spatial_terminal_coordination": "terminal-coordination.json",
    }[task["kind"]]
    if (root / name / filename).is_file() or task["status"] == "pass":
        try:
            if task["kind"] == "spatial_terminal_ifc":
                from ..spatial_terminal_ifc import verify as verify_terminal_model

                verify_terminal_model(root / name)
            elif task["kind"] == "spatial_terminal_inlets":
                from ..spatial_terminal_inlets import verify as verify_inlet_model

                verify_inlet_model(root / name)
            elif task["kind"] == "spatial_terminal_stubs":
                from ..spatial_terminal_stubs import verify as verify_stub_model

                verify_stub_model(root / name)
            else:
                from ..spatial_terminal_coordination import (
                    verify as verify_terminal_collision,
                )

                checked = verify_terminal_collision(root / name)
                if checked["summary"]["status"] != task["status"]:
                    raise ValueError("Coordination workflow status differs")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            issues.append("spatial BIM evidence invalid: " + name + ": " + str(exc))


def verify_spatial_terminal_native(evidence: Evidence, name: str, task: dict) -> None:
    root = evidence.root
    issues = evidence.issues
    if (root / name / "spatial-native.json").is_file() or task["status"] == "pass":
        try:
            from ..spatial_terminal_native import verify as verify_native_spatial

            verify_native_spatial(root / name)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            issues.append("spatial native evidence invalid: " + name + ": " + str(exc))


def verify_spatial_terminal_drawing(evidence: Evidence, name: str, task: dict) -> None:
    root = evidence.root
    issues = evidence.issues
    if (root / name / "drawing.json").is_file() or task["status"] == "pass":
        try:
            from ..spatial_terminal_drawing import verify as verify_terminal_drawing

            verify_terminal_drawing(root / name)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            issues.append("spatial drawing evidence invalid: " + name + ": " + str(exc))


def verify_spatial_terminal_performance(evidence: Evidence, name: str, task: dict) -> None:
    root = evidence.root
    issues = evidence.issues
    if (root / name / "terminal-performance.json").is_file() or task["status"] == "pass":
        try:
            from ..spatial_terminal_performance import verify as verify_terminal_points

            verify_terminal_points(root / name)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            issues.append("spatial terminal performance evidence invalid: " + name + ": " + str(exc))


def verify_spatial_air_allocation(evidence: Evidence, name: str, task: dict) -> None:
    root = evidence.root
    issues = evidence.issues
    if (root / name / "terminal-allocation.json").is_file() or task["status"] == "pass":
        try:
            from ..spatial_air_allocation import verify as verify_space_allocation

            verify_space_allocation(root / name)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            issues.append("spatial terminal allocation evidence invalid: " + name + ": " + str(exc))


def verify_spatial_air_balance(evidence: Evidence, name: str, task: dict) -> None:
    root = evidence.root
    issues = evidence.issues
    if (root / name / "air-balance.json").is_file() or task["status"] == "pass":
        try:
            from ..spatial_air_balance import verify as verify_space_balance

            verify_space_balance(root / name)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            issues.append("spatial air balance evidence invalid: " + name + ": " + str(exc))


def verify_spatial_lighting_rules(evidence: Evidence, name: str, task: dict) -> None:
    root = evidence.root
    issues = evidence.issues
    if (root / name / "spatial-lighting-rules.json").is_file():
        try:
            from ..spatial_lighting_rules import verify as verify_spatial_rules

            verify_spatial_rules(root / name)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            issues.append("spatial lighting evidence invalid: " + name + ": " + str(exc))
