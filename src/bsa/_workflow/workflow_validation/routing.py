"""Input checks for routing tasks."""

from ..engine import ProjectError
from ..workflow_artifacts import IFC_ARTIFACTS
from ..workflow_sources import local_path, read_json
from .context import ValidationContext


def check_route_pressure(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    if set(task) - {"id", "kind", "depends_on", "basis", "requires_pass", "description"}:
        raise ProjectError(
            "Extended pressure inherits exact material-checked model/network; replacement files forbidden"
        )
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] != "route_material":
        raise ProjectError("Extended pressure needs earlier local material QA")
    from ..route_pressure import validate

    basis = local_path(root, task.get("basis"))
    inputs.add(basis)
    validate(read_json(basis))


def check_route_material(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    if set(task) - {"id", "kind", "depends_on", "basis", "requires_pass", "description"}:
        raise ProjectError("Material QA inherits exact joined model; replacement files forbidden")
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] != "route_join":
        raise ProjectError("Material QA needs earlier source-bound joined route")
    from ..route_material import validate

    basis = local_path(root, task.get("basis"))
    inputs.add(basis)
    validate(read_json(basis))


def check_route_join(task: dict, context: ValidationContext) -> None:
    prior = context.prior
    if set(task) - {"id", "kind", "depends_on", "requires_pass", "description"}:
        raise ProjectError("Route join inherits source and selected route; replacement files forbidden")
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] != "route_ports":
        raise ProjectError("Route join needs earlier source-port route")


def check_route_ports(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    files = {key: local_path(root, task.get(key)) for key in ("basis", "routing", "settings", "network")}
    inputs.update(files.values())
    if any(key in read_json(files["routing"]) for key in ("start_m", "end_m", "endpoint_directions")):
        raise ProjectError("Port routing template must not replace native endpoint geometry")
    parent = task.get("depends_on")
    if parent:
        if parent not in prior or prior[parent]["kind"] not in IFC_ARTIFACTS or "ifc" in task:
            raise ProjectError("Port route needs earlier saved IFC producer and no replacement IFC")
    else:
        source = local_path(root, task.get("ifc"))
        inputs.add(source)
        from ..route_ports import prepare

        derived, _ = prepare(
            source, read_json(files["basis"]), read_json(files["routing"]), read_json(files["settings"])
        )
        from ..route_optimize import select

        select(derived, read_json(files["settings"]), read_json(files["network"]))


def check_route_inputs(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    kind = task["kind"]
    files = [local_path(root, task.get(key)) for key in ("routing", "settings", "network")]
    inputs.update(files)
    if kind == "route_model":
        from ..route_model import compile_route

        compile_route(*(read_json(f) for f in files))
    else:
        from ..route_optimize import select

        select(*(read_json(f) for f in files))


RULES = (
    (("route_pressure",), check_route_pressure),
    (("route_material",), check_route_material),
    (("route_join",), check_route_join),
    (("route_ports",), check_route_ports),
    (("route_model", "route_optimize"), check_route_inputs),
)
