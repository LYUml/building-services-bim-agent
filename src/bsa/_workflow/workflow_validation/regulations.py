"""Input checks for regulations tasks."""

from pathlib import Path

from bsa import module_source

from ..engine import ProjectError
from ..workflow_sources import local_path, read_json
from .context import ValidationContext


def check_hvac_regulations(task: dict, context: ValidationContext) -> None:
    prior = context.prior
    dependency = task.get("depends_on")
    if dependency not in prior or prior[dependency]["kind"] != "energy":
        raise ProjectError("HVAC regulations require an earlier design-day energy producer")
    if any(k in task for k in ("idf", "project", "variant")):
        raise ProjectError("HVAC regulations read both producer variants; replacement inputs forbidden")


def check_rule_sources(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    kind = task["kind"]
    from ..regulations import source_paths

    pack = local_path(root, task.get("pack"))
    project = local_path(
        root,
        task.get(
            "basis"
            if kind == "hvac_regulations"
            or kind in ("water_pipe_regulations", "plumbing_pump_regulations")
            and task.get("depends_on")
            else "project"
        ),
    )
    directory = task.get("sources")
    if not isinstance(directory, str) or Path(directory).is_absolute():
        raise ProjectError("relative regulation source directory required")
    directory = (root / directory).resolve()
    if not directory.is_relative_to(root):
        raise ProjectError("regulation sources escape plan root")
    official = source_paths(read_json(pack), directory)
    if any(not f.is_file() for f in official):
        raise ProjectError("download required official sources before workflow execution")
    inputs.update({pack, project} | official)
    from ..regulations import method_paths

    inputs.update(method_paths(read_json(pack)))
    if kind in ("electrical_regulations", "lighting_regulations"):
        inputs.update(
            local_path(root, task.get(key))
            for key in (("topology" if kind == "electrical_regulations" else "geometry"), "basis")
        )
    if kind == "electrical_regulations":
        inputs.update(
            module_source(name)
            for name in ("electrical_regulations.py", "electrical_paths.py", "regulations.py", "engine.py")
        )


def check_plumbing_pump_regulations(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    if task.get("depends_on"):
        parent = task["depends_on"]
        if parent not in prior or prior[parent]["kind"] not in ("network_coordination", "ifc_network"):
            raise ProjectError(
                "derived plumbing capacity requires earlier network_coordination or ifc_network"
            )
        if any(k in task for k in ("project", "model", "binding", "ifc", "producer")):
            raise ProjectError("derived plumbing capacity inherits original inputs; replacements forbidden")
    inputs.update(local_path(root, task.get(key)) for key in ("curve", "basis"))


def check_plumbing_pump_set(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    from ..plumbing_pump_set import inputs as pump_set_inputs

    if task.get("depends_on"):
        raise ProjectError("pump set requires explicit sourced scenarios; inheritance unsupported")
    inputs.update(pump_set_inputs(local_path(root, task.get("project")))[2])
    inputs.add(local_path(root, task.get("basis")))


RULES = (
    (("hvac_regulations",), check_hvac_regulations),
    (
        (
            "plumbing_pump_set",
            "plumbing_pump_regulations",
            "epanet_pipe_regulations",
            "regulations",
            "electrical_regulations",
            "lighting_regulations",
            "hvac_regulations",
            "water_pipe_regulations",
            "regulated_water_model",
        ),
        check_rule_sources,
    ),
    (("plumbing_pump_regulations",), check_plumbing_pump_regulations),
    (("plumbing_pump_set",), check_plumbing_pump_set),
)
