"""Input checks for rectangular tasks."""

from pathlib import Path

from ..engine import ProjectError
from ..workflow_sources import local_path, read_json
from .context import ValidationContext


def check_rectangular_fan_regulations(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    if set(task) - {"id", "kind", "depends_on", "basis", "pack", "sources", "requires_pass", "description"}:
        raise ProjectError("native fan check inherits rectangular producer; replacement inputs forbidden")
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] not in (
        "rectangular_model_design",
        "rectangular_network_binding",
    ):
        raise ProjectError("native fan check requires earlier rectangular native producer")
    from .. import rectangular_fan_regulations, regulations

    pack = local_path(root, task.get("pack"))
    directory = task.get("sources")
    if (
        not isinstance(directory, str)
        or Path(directory).is_absolute()
        or not (root / directory).resolve().is_relative_to(root)
    ):
        raise ProjectError("plan-local official source directory required")
    official = regulations.source_paths(read_json(pack), root / directory)
    if any(not f.is_file() for f in official):
        raise ProjectError("download both fan-power official sources before execution")
    inputs.update(
        {pack, local_path(root, task.get("basis")), Path(rectangular_fan_regulations.__file__).resolve()}
        | official
        | regulations.method_paths(read_json(pack))
    )


def check_rectangular_drawing(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    gates = task.get("requires_pass", [])
    if set(task) - {"id", "kind", "depends_on", "settings", "sheet", "requires_pass", "description"}:
        raise ProjectError("rectangular drawing inherits model; replacements forbidden")
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] not in (
        "rectangular_model_design",
        "rectangular_network_binding",
    ):
        raise ProjectError("rectangular drawing requires earlier native rectangular producer")
    if not any(
        x["id"] in gates and x["kind"] == "ifc_clash" and x.get("depends_on") == parent
        for x in prior.values()
    ):
        raise ProjectError("rectangular drawing requires same-model clash prerequisite")
    if any(
        x["id"] in gates and x["kind"] == "rectangular_fan_regulations" and x.get("depends_on") != parent
        for x in prior.values()
    ):
        raise ProjectError("rectangular drawing fan gate checks a different native producer")
    from .. import (
        cad_overlay,
        cad_path_checks,
        cad_text_layout,
        ifc_native,
        rectangular_drawing,
        rectangular_drawing_audit,
    )

    inputs.update(
        (
            local_path(root, task.get("settings")),
            local_path(root, task.get("sheet")),
            Path(rectangular_drawing.__file__).resolve(),
            Path(rectangular_drawing_audit.__file__).resolve(),
            Path(cad_overlay.__file__).resolve(),
            Path(cad_path_checks.__file__).resolve(),
            Path(cad_text_layout.__file__).resolve(),
            Path(ifc_native.__file__).resolve(),
        )
    )


def check_rectangular_model_design(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    if set(task) - {
        "id",
        "kind",
        "project",
        "model",
        "binding",
        "catalogue",
        "geometry",
        "requires_pass",
        "description",
    }:
        raise ProjectError("rectangular model design requires project/model/binding/catalogue/geometry only")
    from .. import (
        bim,
        circular_geometry,
        network,
        network_binding,
        network_design,
        network_model_design,
        rectangular_binding,
        rectangular_design,
        rectangular_elbow,
        rectangular_geometry,
        rectangular_model_design,
        rectangular_network,
    )

    inputs.update(
        local_path(root, task.get(key)) for key in ("project", "model", "binding", "catalogue", "geometry")
    )
    inputs.update(
        Path(module.__file__).resolve()
        for module in (
            rectangular_model_design,
            rectangular_design,
            rectangular_binding,
            rectangular_network,
            network_design,
            network_model_design,
            network_binding,
            network,
            bim,
            rectangular_geometry,
            rectangular_elbow,
            circular_geometry,
        )
    )


def check_rectangular_network_binding(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    if set(task) - {"id", "kind", "project", "model", "binding", "requires_pass", "description"}:
        raise ProjectError("rectangular binding requires project/model/binding only")
    from .. import (
        bim,
        circular_geometry,
        network,
        network_binding,
        rectangular_binding,
        rectangular_elbow,
        rectangular_geometry,
        rectangular_network,
    )

    inputs.update(local_path(root, task.get(key)) for key in ("project", "model", "binding"))
    inputs.update(
        Path(module.__file__).resolve()
        for module in (
            rectangular_binding,
            rectangular_network,
            network_binding,
            network,
            bim,
            rectangular_geometry,
            rectangular_elbow,
            circular_geometry,
        )
    )


def check_rectangular_network_design(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    if set(task) - {"id", "kind", "project", "catalogue", "requires_pass", "description"}:
        raise ProjectError("rectangular design requires project and catalogue only")
    from .. import network, network_design, rectangular_design, rectangular_network

    inputs.update((local_path(root, task.get("project")), local_path(root, task.get("catalogue"))))
    inputs.update(
        Path(module.__file__).resolve()
        for module in (rectangular_design, rectangular_network, network_design, network)
    )


def check_rectangular_network(task: dict, context: ValidationContext) -> None:
    inputs = context.inputs
    prior = context.prior
    if set(task) - {"id", "kind", "project", "depends_on", "requires_pass", "description"}:
        raise ProjectError("rectangular network accepts project or selection producer only")
    if task.get("depends_on"):
        if (
            "project" in task
            or task["depends_on"] not in prior
            or prior[task["depends_on"]]["kind"] != "rectangular_network_design"
        ):
            raise ProjectError(
                "rectangular network requires earlier sizing producer and no replacement project"
            )
    from .. import network, rectangular_network

    inputs.update((Path(rectangular_network.__file__).resolve(), Path(network.__file__).resolve()))


RULES = (
    (("rectangular_fan_regulations",), check_rectangular_fan_regulations),
    (("rectangular_drawing",), check_rectangular_drawing),
    (("rectangular_model_design",), check_rectangular_model_design),
    (("rectangular_network_binding",), check_rectangular_network_binding),
    (("rectangular_network_design",), check_rectangular_network_design),
    (("rectangular_network",), check_rectangular_network),
)
