"""Input checks for spatial tasks."""

from pathlib import Path

from bsa import module_source

from ..engine import ProjectError
from ..workflow_sources import local_path, read_json
from .context import ValidationContext


def check_terminal_model(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    kind = task["kind"]
    field = "policy" if kind == "spatial_terminal_coordination" else "basis"
    parent_kind = (
        ("spatial_terminal_performance",)
        if kind == "spatial_terminal_ifc"
        else ("spatial_terminal_ifc",)
        if kind == "spatial_terminal_inlets"
        else ("spatial_terminal_inlets",)
        if kind == "spatial_terminal_stubs"
        else ("spatial_terminal_ifc", "spatial_terminal_inlets", "spatial_terminal_stubs")
    )
    if set(task) - {"id", "kind", "depends_on", field, "requires_pass", "description"}:
        raise ProjectError("Spatial BIM tasks inherit exact source;replacement IFC/flows forbidden")
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] not in parent_kind:
        raise ProjectError("Spatial BIM task requires earlier " + str(parent_kind))
    inputs.add(local_path(root, task.get(field)))
    names = ["spatial_terminal_ifc.py", "ifc_spatial_terminals.py", "box_geometry.py"]
    if kind in ("spatial_terminal_inlets", "spatial_terminal_stubs", "spatial_terminal_coordination"):
        names += [
            "spatial_terminal_inlets.py",
            "ifc_spatial_inlets.py",
            "spatial_terminal_model.py",
            "spatial_terminal_stubs.py",
            "ifc_spatial_stubs.py",
            "circular_geometry.py",
        ]
    if kind == "spatial_terminal_coordination":
        from ..clash import validate_policy

        validate_policy(read_json(local_path(root, task.get(field))))
        names += [
            "spatial_terminal_coordination.py",
            "clash.py",
            "solid_clash.py",
            "circular_geometry.py",
            "contact_clearance.py",
        ]
    inputs.update(module_source(name) for name in names)


def check_spatial_terminal_native(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    if set(task) - {"id", "kind", "depends_on", "settings", "requires_pass", "description"}:
        raise ProjectError("Spatial native task inherits its drawing;replacement sources/runtime forbidden")
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] != "spatial_terminal_drawing":
        raise ProjectError("Spatial native requires earlier spatial drawing")
    inputs.add(local_path(root, task.get("settings")))
    inputs.update(
        module_source(name)
        for name in (
            "spatial_terminal_native.py",
            "spatial_terminal_drawing.py",
            "duct_sheet_native.py",
            "cad_sheet.py",
            "pdf_geometry.py",
            "cad_intake.py",
            "native_cad.py",
        )
    )


def check_spatial_terminal_drawing(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    if set(task) - {"id", "kind", "depends_on", "settings", "requires_pass", "description"}:
        raise ProjectError("Spatial drawing inherits allocation;replacement geometry forbidden")
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] != "spatial_air_allocation":
        raise ProjectError("Spatial drawing requires earlier terminal allocation")
    inputs.add(local_path(root, task.get("settings")))
    inputs.add(module_source("spatial_terminal_drawing.py"))


def check_spatial_terminal_performance(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    if set(task) - {"id", "kind", "depends_on", "basis", "requires_pass", "description"}:
        raise ProjectError("Spatial terminal performance inherits allocation;replacement flows forbidden")
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] != "spatial_air_allocation":
        raise ProjectError("Spatial performance requires earlier inherited terminal allocation")
    from ..spatial_terminal_performance import method_pins, selections

    _, selection_pins = selections(local_path(root, task.get("basis")))
    inputs.update(Path(name) for name in selection_pins)
    inputs.update(Path(name) for name in method_pins())


def check_spatial_air_allocation(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    if set(task) - {"id", "kind", "depends_on", "basis", "requires_pass", "description"}:
        raise ProjectError(
            "Spatial terminal allocation inherits source balance;replacement flows/geometry forbidden"
        )
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] != "spatial_air_balance":
        raise ProjectError("Spatial terminal allocation requires earlier spatial air balance")
    inputs.add(local_path(root, task.get("basis")))
    inputs.update(
        module_source(name)
        for name in (
            "spatial_air_allocation.py",
            "spatial_air_balance.py",
            "air_allocation.py",
            "air_load.py",
            "service_areas.py",
        )
    )


def check_spatial_air_balance(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    if set(task) - {"id", "kind", "depends_on", "basis", "requires_pass", "description"}:
        raise ProjectError("Spatial air balance inherits source areas;replacement geometry forbidden")
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] != "module_exchange":
        raise ProjectError("Spatial air balance requires earlier neutral space producer")
    inputs.add(local_path(root, task.get("basis")))
    inputs.update(module_source(name) for name in ("spatial_air_balance.py", "air_load.py"))


def check_spatial_lighting_rules(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    if set(task) - {"id", "kind", "depends_on", "basis", "pack", "sources", "requires_pass", "description"}:
        raise ProjectError("Spatial lighting rules inherit neutral geometry;replacement model/area forbidden")
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] != "module_exchange":
        raise ProjectError("Spatial lighting rules require earlier neutral module producer")
    directory = task.get("sources")
    if (
        not isinstance(directory, str)
        or Path(directory).is_absolute()
        or not (root / directory).resolve().is_relative_to(root)
    ):
        raise ProjectError("Plan-local official rule source directory required")
    from ..spatial_lighting_rules import input_paths

    files, _ = input_paths(
        local_path(root, task.get("basis")), local_path(root, task.get("pack")), root / directory
    )
    inputs.update(files)


RULES = (
    (
        (
            "spatial_terminal_ifc",
            "spatial_terminal_inlets",
            "spatial_terminal_stubs",
            "spatial_terminal_coordination",
        ),
        check_terminal_model,
    ),
    (("spatial_terminal_native",), check_spatial_terminal_native),
    (("spatial_terminal_drawing",), check_spatial_terminal_drawing),
    (("spatial_terminal_performance",), check_spatial_terminal_performance),
    (("spatial_air_allocation",), check_spatial_air_allocation),
    (("spatial_air_balance",), check_spatial_air_balance),
    (("spatial_lighting_rules",), check_spatial_lighting_rules),
)
