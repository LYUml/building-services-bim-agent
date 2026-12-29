"""Input checks for electrical tasks."""

from ..workflow_sources import local_path, read_json
from .context import ValidationContext


def check_electrical_coordination(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    inputs.add(local_path(root, task.get("geometry")))


def check_electrical_fault(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    from ..electrical_fault import prepare

    faults = local_path(root, task.get("faults"))
    inputs.add(faults)
    prepare(read_json(local_path(root, task["project"])), read_json(faults))


def check_electrical_lighting(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    from ..lighting_binding import prepare

    ep = local_path(root, task.get("project"))
    gp = local_path(root, task.get("geometry"))
    op = local_path(root, task.get("optical"))
    inputs.update((gp, op))
    _, ies_inputs, _, _ = prepare(read_json(ep), read_json(gp), read_json(op), op.parent)
    inputs.update(ies_inputs)


RULES = (
    (("electrical_coordination",), check_electrical_coordination),
    (("electrical_fault",), check_electrical_fault),
    (("electrical_lighting",), check_electrical_lighting),
)
