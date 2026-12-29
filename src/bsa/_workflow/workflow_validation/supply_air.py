"""Input checks for supply air tasks."""

import json
from pathlib import Path

from bsa import module_source

from ..engine import ProjectError
from ..source_refs import file_hash as digest
from ..workflow_sources import local_path, read_json
from .context import ValidationContext


def check_air_allocation(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    from .. import air_allocation, air_load, service_areas

    if set(task) - {"id", "kind", "project", "requires_pass", "description"}:
        raise ProjectError("air allocation requires explicit project only")
    project = local_path(root, task.get("project"))
    settings = json.loads(project.read_text(encoding="utf-8-sig"))
    relative = settings.get("boundary")
    if not isinstance(relative, str) or Path(relative).is_absolute():
        raise ProjectError("allocation boundary must use a relative path")
    boundary = local_path(root, str(project.parent.relative_to(root) / relative))
    if digest(boundary) != settings.get("boundary_sha256"):
        raise ProjectError("allocation boundary source hash mismatch")
    inputs.update((project, boundary))
    for reference in air_allocation.reference_files(project, settings):
        if not reference.is_relative_to(root):
            raise ProjectError("Allocation reference must stay within plan root")
        inputs.add(reference)
    inputs.update(Path(m.__file__).resolve() for m in (air_allocation, air_load, service_areas))


def check_duct_sheet_native(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    from .. import cad_intake, cad_sheet, duct_sheet_native, native_cad

    if set(task) - {"id", "kind", "depends_on", "settings", "requires_pass", "description"}:
        raise ProjectError("native duct sheet inherits drawing; replacement/runtime fields forbidden")
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] != "duct_sheet":
        raise ProjectError("native duct sheet requires an earlier prepared duct sheet")
    settings = local_path(root, task.get("settings"))
    if set(read_json(settings)) - {"flow_labels"} != {"layers", "sheet"}:
        raise ProjectError("inherited native settings exclude drawing hash override")
    inputs.add(settings)
    inputs.update(Path(m.__file__).resolve() for m in (duct_sheet_native, cad_sheet, cad_intake, native_cad))
    if "flow_labels" in read_json(settings):
        inputs.update(module_source(name) for name in ("duct_flow_labels.py", "air_tree_flow.py"))


def check_duct_sheet(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    from .. import cad_intake, duct_sheet

    if set(task) - {
        "id",
        "kind",
        "depends_on",
        "drawing",
        "binding",
        "writer",
        "requires_pass",
        "description",
    }:
        raise ProjectError("duct sheet inherits schedule; replacement inputs forbidden")
    if task.get("writer", "builtin") not in ("builtin", "uc4n"):
        raise ProjectError("Unknown duct sheet writer")
    if task.get("writer") == "uc4n":
        from .. import autocad_schedule, duct_sheet_provider

        inputs.update(
            [
                Path(duct_sheet_provider.__file__),
                Path(autocad_schedule.__file__),
                *autocad_schedule.entities.methods(),
            ]
        )
        inputs.update(Path(m.__file__) for m in autocad_schedule.CONTROLS)
    parent = task.get("depends_on")
    if parent not in prior or prior[parent]["kind"] != "duct_schedule":
        raise ProjectError("duct sheet requires an earlier duct schedule")
    drawing = local_path(root, task.get("drawing"))
    binding = local_path(root, task.get("binding"))
    spec = read_json(binding)
    if set(spec) - {"flow_arrows"} != {"source_sha256", "basis", "sections"}:
        raise ProjectError("inherited sheet binding excludes schedule override")
    if digest(drawing) != spec["source_sha256"]:
        raise ProjectError("duct sheet source drawing hash mismatch")
    inputs.update(
        (drawing, binding, Path(duct_sheet.__file__).resolve(), Path(cad_intake.__file__).resolve())
    )


def check_duct_schedule(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    from .. import air_tree_flow, duct_equivalent, duct_schedule

    if set(task) - {"id", "kind", "project", "depends_on", "requires_pass", "description"}:
        raise ProjectError("duct schedule requires explicit project only")
    if "depends_on" in task:
        parent = task["depends_on"]
        if parent not in prior or prior[parent]["kind"] != "air_allocation":
            raise ProjectError("duct schedule must inherit an earlier air allocation")
    inputs.add(local_path(root, task.get("project")))
    inputs.update(Path(m.__file__).resolve() for m in (duct_schedule, duct_equivalent, air_tree_flow))


def check_terminal_throw(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    prior = context.prior
    from .. import terminal_throw

    if set(task) - {"id", "kind", "project", "depends_on", "requires_pass", "description"}:
        raise ProjectError("terminal lookup requires explicit project only")
    if "depends_on" in task:
        parent = task["depends_on"]
        if parent not in prior or prior[parent]["kind"] != "air_allocation":
            raise ProjectError("terminal lookup must inherit an earlier air allocation")
    project = local_path(root, task.get("project"))
    settings = json.loads(project.read_text(encoding="utf-8-sig"))
    relative = settings.get("catalogue")
    if not isinstance(relative, str) or Path(relative).is_absolute():
        raise ProjectError("terminal catalogue must use a relative path")
    catalogue = local_path(root, str(project.parent.relative_to(root) / relative))
    if digest(catalogue) != settings.get("catalogue_sha256"):
        raise ProjectError("terminal catalogue source hash mismatch")
    inputs.update((project, catalogue, Path(terminal_throw.__file__).resolve()))
    original = terminal_throw.source_document(catalogue)
    if original:
        if not original[0].is_relative_to(root):
            raise ProjectError("Original terminal catalogue PDF must be plan-local")
        inputs.add(original[0])


RULES = (
    (("air_allocation",), check_air_allocation),
    (("duct_sheet_native",), check_duct_sheet_native),
    (("duct_sheet",), check_duct_sheet),
    (("duct_schedule",), check_duct_schedule),
    (("terminal_throw",), check_terminal_throw),
)
