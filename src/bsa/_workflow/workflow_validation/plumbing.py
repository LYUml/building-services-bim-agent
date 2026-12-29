"""Input checks for plumbing tasks."""

from pathlib import Path

from ..engine import ProjectError
from ..workflow_sources import local_path, read_json
from .context import ValidationContext


def check_drainage_stack_demand(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    from .. import drainage_stack_demand, plumbing_demand, plumbing_demand_study

    if set(task) - {"id", "kind", "depends_on", "basis", "requires_pass", "description"}:
        raise ProjectError("Stack demand inherits connection inventory; replacement project forbidden")
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] != "drainage_connections":
        raise ProjectError("Stack demand requires an earlier drainage_connections producer")
    basis = local_path(root, task.get("basis"))
    for path in plumbing_demand_study.pinned_references(basis, read_json(basis)):
        if not Path(path).is_relative_to(root):
            raise ProjectError("Stack demand references must stay within plan root")
        inputs.add(Path(path))
    inputs.update(
        Path(m.__file__).resolve() for m in (drainage_stack_demand, plumbing_demand, plumbing_demand_study)
    )


def check_drainage_connections(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    from .. import drainage_connections, drainage_scope, plumbing_demand_study

    if set(task) - {"id", "kind", "project", "requires_pass", "description"}:
        raise ProjectError("drainage connection task accepts a source project and ordinary gates")
    project = local_path(root, task.get("project"))
    settings = read_json(project)
    for path in plumbing_demand_study.pinned_references(project, settings):
        if not Path(path).is_relative_to(root):
            raise ProjectError("Drainage reference must stay within plan root")
        inputs.add(Path(path))
    inputs.update(
        Path(m.__file__).resolve() for m in (drainage_connections, drainage_scope, plumbing_demand_study)
    )


def check_fixture_demand(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    from .. import discharge_demand_study, plumbing_demand, plumbing_demand_study

    if set(task) - {"id", "kind", "project", "requires_pass", "description"}:
        raise ProjectError("demand task accepts only a source project and ordinary gates")
    project = local_path(root, task.get("project"))
    settings = read_json(project)
    for path in plumbing_demand_study.pinned_references(project, settings):
        if not Path(path).is_relative_to(root):
            raise ProjectError("Demand reference must stay within plan root")
        inputs.add(Path(path))
    inputs.update(
        Path(m.__file__).resolve() for m in (plumbing_demand_study, discharge_demand_study, plumbing_demand)
    )


def check_drainage_input(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    if set(task) - {"id", "kind", "project", "requires_pass", "description"}:
        raise ProjectError("drainage preparation requires explicit project only")
    inputs.add(local_path(root, task.get("project")))


RULES = (
    (("drainage_stack_demand",), check_drainage_stack_demand),
    (("drainage_connections",), check_drainage_connections),
    (("plumbing_demand", "discharge_demand"), check_fixture_demand),
    (("drainage_input",), check_drainage_input),
)
