"""Input checks for networks tasks."""

from ..workflow_sources import local_path, read_json
from .context import ValidationContext


def check_network_design(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    from ..network_design import validate_catalogue

    catalogue = local_path(root, task.get("catalogue"))
    inputs.add(catalogue)
    validate_catalogue(read_json(local_path(root, task["project"])), read_json(catalogue))


def check_regulated_water_model(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    inputs.update(local_path(root, task.get(key)) for key in ("basis", "classifications"))


def check_network_model(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    from ..network_model_design import prepare

    files = [
        local_path(root, task.get(key)) for key in ("project", "model", "binding", "catalogue", "geometry")
    ]
    inputs.update(files)
    prepare(*(read_json(f) for f in files))


def check_network_coordination(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    from ..network_binding import prepare

    model = local_path(root, task.get("model"))
    binding = local_path(root, task.get("binding"))
    inputs.update((local_path(root, task.get("project")), model, binding))
    prepare(read_json(local_path(root, task.get("project"))), read_json(model), read_json(binding))


RULES = (
    (("network_design",), check_network_design),
    (("regulated_water_model",), check_regulated_water_model),
    (("network_model_design", "regulated_water_model"), check_network_model),
    (("network_coordination",), check_network_coordination),
)
