"""Input checks for project tasks."""

from ..workflow_sources import local_path
from .context import ValidationContext


def check_project_file(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    kind = task["kind"]
    if not (kind in ("water_network", "rectangular_network", "annual_energy") and task.get("depends_on")):
        inputs.add(local_path(root, task.get("project")))


RULES = (
    (
        (
            "electrical",
            "electrical_fault",
            "electrical_coordination",
            "electrical_lighting",
            "energy",
            "annual_energy",
            "annual_energy_ifc",
            "bim",
            "network",
            "rectangular_network",
            "water_network",
            "water_coordination",
            "network_design",
            "network_model_design",
            "lighting",
        ),
        check_project_file,
    ),
)
