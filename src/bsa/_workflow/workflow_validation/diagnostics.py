"""Input checks for diagnostics tasks."""

from bsa import module_source

from ..engine import ProjectError
from ..workflow_sources import local_path
from .context import ValidationContext


def check_ifc_port_gap_review(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    import math

    if set(task) - {
        "id",
        "kind",
        "source",
        "baseline",
        "tolerance_m",
        "max_port_shift_m",
        "alignment",
        "export_bcf",
        "requires_pass",
        "description",
    }:
        raise ProjectError("IFC port gap review requires a saved IFC and a declared tolerance")
    tolerance = task.get("tolerance_m")
    if type(tolerance) not in (int, float) or not math.isfinite(tolerance) or tolerance <= 0:
        raise ProjectError("IFC port gap review requires a positive finite tolerance in metres")
    inputs.add(local_path(root, task.get("source")))
    if "baseline" in task:
        inputs.add(local_path(root, task["baseline"]))
    if "alignment" in task:
        if "baseline" not in task:
            raise ProjectError("IFC coordinate alignment requires a baseline")
        inputs.add(local_path(root, task["alignment"]))
    if "max_port_shift_m" in task:
        shift = task["max_port_shift_m"]
        if (
            "baseline" not in task
            or type(shift) not in (int, float)
            or not math.isfinite(shift)
            or shift <= 0
        ):
            raise ProjectError(
                "IFC port shift limit requires a baseline and a positive finite value in metres"
            )
    inputs.add(module_source("ifc_port_inventory.py"))
    if "export_bcf" in task and type(task["export_bcf"]) is not bool:
        raise ProjectError("IFC port BCF export requires a Boolean flag")
    if task.get("export_bcf"):
        inputs.add(module_source("ifc_port_bcf.py"))


def check_revit_inventory_check(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    if set(task) - {
        "id",
        "kind",
        "inventory",
        "model",
        "tolerance_m",
        "requires_pass",
        "description",
        "expected_connections",
        "automation_receipt",
    }:
        raise ProjectError("Revit check requires explicit saved inventory/model and tolerance")
    import math

    tolerance = task.get("tolerance_m")
    if type(tolerance) not in (int, float) or not math.isfinite(tolerance) or tolerance <= 0:
        raise ProjectError("Revit check requires a positive finite tolerance in metres")
    inputs.update(local_path(root, task.get(k)) for k in ("inventory", "model"))
    inputs.update(
        local_path(root, task[key]) for key in ("expected_connections", "automation_receipt") if key in task
    )


RULES = (
    (("ifc_port_gap_review",), check_ifc_port_gap_review),
    (("revit_inventory_check",), check_revit_inventory_check),
)
