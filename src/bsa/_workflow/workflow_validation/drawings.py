"""Input checks for drawings tasks."""

from bsa import module_source

from ..engine import ProjectError
from ..workflow_sources import local_path, read_json
from .context import ValidationContext


def check_drawing_document(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    if set(task) - {"id", "kind", "project", "requires_pass", "description"}:
        raise ProjectError(
            "General drawing task accepts a declared document and prior gates only; runtimes are host arguments"
        )
    from .. import drawing_access

    project = local_path(root, task.get("project"))
    inputs.update(drawing_access.workflow_inputs(project))


def check_drawing_intake(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    drawing = local_path(root, task.get("drawing"))
    inputs.add(drawing)
    if drawing.suffix.lower() not in (".dwg", ".dxf"):
        raise ProjectError("drawing intake requires DWG or DXF")
    if task.get("selection"):
        inputs.add(local_path(root, task["selection"]))


def check_base_overlay(task: dict, context: ValidationContext) -> None:
    root = context.root
    inputs = context.inputs
    from ..cad_overlay import validate_settings

    for field in ("project", "drawing", "selection", "settings"):
        inputs.add(local_path(root, task.get(field)))
    validate_settings(read_json(local_path(root, task["settings"])))
    methods = [
        "cad_overlay.py", "cad_path_checks.py", "cad_intake.py", "native_cad.py",
        "engine.py", "project_inputs.py", "source_refs.py",
    ]
    if task.get("sheet"):
        inputs.add(local_path(root, task["sheet"]))
        methods.extend(("cad_sheet.py", "cad_text_layout.py", "pdf_geometry.py"))
    inputs.update(module_source(name) for name in methods)


def check_native_cad(task: dict, context: ValidationContext) -> None:
    prior = context.prior
    if task.get("depends_on") not in prior:
        raise ProjectError("native task must depend on an earlier electrical task")
    if prior[task["depends_on"]]["kind"] not in (
        "electrical",
        "electrical_coordination",
        "electrical_lighting",
    ):
        raise ProjectError("native task requires electrical or coordinated electrical overlay")


RULES = (
    (("drawing_document",), check_drawing_document),
    (("drawing_intake",), check_drawing_intake),
    (("base_overlay",), check_base_overlay),
    (("native_cad",), check_native_cad),
)
