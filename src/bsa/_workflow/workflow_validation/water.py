"""Input checks for water tasks."""

from pathlib import Path

from ..engine import ProjectError
from ..workflow_artifacts import IFC_ARTIFACTS, NETWORK_ARTIFACTS
from ..workflow_sources import local_path, read_json
from .context import ValidationContext


def check_circulation_pump_design(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    from ..circulation_pump_design import candidates
    from ..regulations import source_paths

    catalogue = local_path(root, task.get("catalogue"))
    pack = local_path(root, task.get("pack"))
    parent = task.get("depends_on")
    if parent:
        if parent not in prior or prior[parent]["kind"] != "water_coordination" or "project" in task:
            raise ProjectError(
                "inherited pump screening requires earlier water_coordination and no replacement project"
            )
        producer = prior[parent]
        project = local_path(root, producer["project"])
    else:
        project = local_path(root, task.get("project"))
    if not parent:
        candidates(read_json(project), read_json(catalogue))
    directory = task.get("sources")
    if not isinstance(directory, str) or Path(directory).is_absolute():
        raise ProjectError("relative regulation source directory required")
    directory = (root / directory).resolve()
    if not directory.is_relative_to(root):
        raise ProjectError("regulation sources escape plan root")
    official = source_paths(read_json(pack), directory)
    if any(not f.is_file() for f in official):
        raise ProjectError("download required official sources before workflow execution")
    inputs.update(
        {
            project,
            catalogue,
            pack,
            local_path(root, task.get("thermal_basis")),
            local_path(root, task.get("rule_basis")),
        }
        | official
    )


def check_selected_pump_ifc(task: dict, context: ValidationContext) -> None:
    prior = context.prior
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] != "circulation_pump_design":
        raise ProjectError("selected IFC requires earlier pump screening")
    screen = prior[parent]
    if not screen.get("depends_on"):
        raise ProjectError("selected IFC requires screening inherited from water_coordination")
    if any(
        k in task
        for k in ("project", "ifc", "template", "binding", "catalogue", "producer", "screening", "ifc_from")
    ):
        raise ProjectError("selected IFC inherits all inputs; replacements forbidden")


def check_ifc_circulation_checks(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] not in ("water_coordination", "selected_pump_ifc"):
        raise ProjectError("IFC circulation checks require earlier water_coordination or selected_pump_ifc")
    if any(k in task for k in ("project", "template", "binding", "ifc", "producer")):
        raise ProjectError("IFC circulation checks inherit producer inputs; replacements forbidden")
    from ..regulations import source_paths

    pack = local_path(root, task.get("pack"))
    directory = task.get("sources")
    if not isinstance(directory, str) or Path(directory).is_absolute():
        raise ProjectError("relative regulation source directory required")
    directory = (root / directory).resolve()
    if not directory.is_relative_to(root):
        raise ProjectError("regulation sources escape plan root")
    official = source_paths(read_json(pack), directory)
    if any(not f.is_file() for f in official):
        raise ProjectError("download required official sources before workflow execution")
    inputs.update(
        {pack, local_path(root, task.get("thermal_basis")), local_path(root, task.get("rule_basis"))}
        | official
    )


def check_epanet_pipe_regulations(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    from ..epanet import validate as validate_water

    validate_water(read_json(local_path(root, task["project"])))
    inputs.add(local_path(root, task.get("basis")))
    if task.get("depends_on"):
        raise ProjectError("EPANET rules require explicit project; depends_on unsupported")


def check_water_pipe_regulations(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    if task.get("depends_on"):
        parent = task["depends_on"]
        if task.get("project") or parent not in prior or prior[parent]["kind"] != "network_coordination":
            raise ProjectError(
                "derived water rules require earlier network_coordination and no replacement project"
            )
    inputs.add(local_path(root, task.get("basis")))


def check_circulation_duty(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    from ..circulation_duty import validate as validate_duty
    from ..epanet import validate as validate_water

    project = local_path(root, task.get("project"))
    basis = local_path(root, task.get("basis"))
    if task.get("depends_on"):
        raise ProjectError("circulation duty executes fresh project; depends_on not supported")
    inputs.update((project, basis))
    validate_duty(read_json(basis), validate_water(read_json(project)))


def check_water_network(task: dict, context: ValidationContext) -> None:
    root = context.root
    prior = context.prior
    if task.get("depends_on"):
        parent = task["depends_on"]
        if parent not in prior or prior[parent]["kind"] != "circulation_pump_design" or "project" in task:
            raise ProjectError(
                "selected water network requires earlier pump screening and no replacement project"
            )
    else:
        from ..epanet import validate

        validate(read_json(local_path(root, task["project"])))


def check_pump_operating_point(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    from ..pump import prepare, validate_curve

    curve = local_path(root, task.get("curve"))
    inputs.add(curve)
    validate_curve(read_json(curve))
    if bool(task.get("project")) == bool(task.get("depends_on")):
        raise ProjectError("pump task requires exactly one network input or earlier network producer")
    if task.get("depends_on"):
        if task["depends_on"] not in prior or prior[task["depends_on"]]["kind"] not in NETWORK_ARTIFACTS:
            raise ProjectError("pump dependency must be an earlier supported network producer")
    else:
        pump_network = local_path(root, task.get("project"))
        inputs.add(pump_network)
        prepare(read_json(pump_network), read_json(curve))


def check_pump_electrical(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    from .. import ifc_property_units, pump_electrical

    inputs.update(Path(m.__file__).resolve() for m in (pump_electrical, ifc_property_units))
    from ..pump_electrical import validate_link

    for key in ("project", "network_binding", "link"):
        inputs.add(local_path(root, task.get(key)))
    validate_link(read_json(local_path(root, task["link"])))
    if task.get("depends_on") not in prior or prior[task["depends_on"]]["kind"] != "pump_operating_point":
        raise ProjectError("pump electrical binding requires an earlier pump operating-point task")
    if task.get("ifc_from") not in prior or prior[task["ifc_from"]]["kind"] not in IFC_ARTIFACTS:
        raise ProjectError("pump electrical binding requires an earlier supported IFC producer")


RULES = (
    (("circulation_pump_design",), check_circulation_pump_design),
    (("selected_pump_ifc",), check_selected_pump_ifc),
    (("ifc_circulation_checks",), check_ifc_circulation_checks),
    (("epanet_pipe_regulations",), check_epanet_pipe_regulations),
    (("water_pipe_regulations",), check_water_pipe_regulations),
    (("circulation_duty",), check_circulation_duty),
    (("water_network",), check_water_network),
    (("pump_operating_point",), check_pump_operating_point),
    (("pump_electrical",), check_pump_electrical),
)
