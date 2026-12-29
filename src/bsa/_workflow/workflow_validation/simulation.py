"""Input checks for simulation tasks."""

from pathlib import Path

from ..engine import ProjectError
from ..workflow_sources import local_path, read_json
from .context import ValidationContext


def check_temperature(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    kind = task["kind"]
    from .. import fds_temperature

    field = "report" if kind == "fds_temperature_review" else "source"
    if set(task) - {"id", "kind", field, "requires_pass", "description", "check"}:
        raise ProjectError("FDS task requires a saved report or pinned source for the selected kind")
    if "check" in task and task["check"] != "uniform_point_temperature":
        raise ProjectError("Unsupported FDS probe acceptance check")
    probe_path = local_path(root, task.get(field))
    if kind == "fds_temperature_review":
        if probe_path.name != "report.json":
            raise ProjectError("FDS review requires the probe report.json")
        inputs.update(fds_temperature.evidence_paths(probe_path.parent))
    else:
        inputs.add(probe_path)
    inputs.add(Path(fds_temperature.__file__).resolve())


def check_annual_energy(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    from ..annual_energy import read_weather, validate

    if task.get("depends_on"):
        if set(task) - {"id", "kind", "depends_on", "weather", "requires_pass", "description"}:
            raise ProjectError("Inherited annual analysis forbids replacement project")
        parent = task["depends_on"]
        if parent not in prior or prior[parent]["kind"] != "module_thermal_project":
            raise ProjectError("Inherited annual analysis requires thermal preparation producer")
        producer = prior[parent]
        data = read_json(local_path(root, producer["project"]))
    else:
        data = validate(read_json(local_path(root, task["project"])))
    weather = local_path(root, task.get("weather"))
    inputs.add(weather)
    read_weather(weather, data["weather"], data["calendar_year"])


def check_lighting(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    from ..lighting import validate as validate_lighting

    lighting_project = local_path(root, task.get("project"))
    inputs.update(validate_lighting(read_json(lighting_project), lighting_project.parent))


RULES = (
    (("fds_temperature_review", "fds_temperature_probe"), check_temperature),
    (("annual_energy",), check_annual_energy),
    (("lighting",), check_lighting),
)
