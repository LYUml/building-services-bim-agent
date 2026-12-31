"""Source files that implement the public workflow API for method pinning."""

from pathlib import Path

from . import module_source, project_inputs

BIM_TASKS = ("bim", "concept_facade")
BIM_VERIFICATION = "bsa.bim-source/1"
_WORKFLOW = Path(__file__).resolve().parent
_SHARED = (
    "workflow.py",
    "workflow_sources.py",
    "workflow_artifacts.py",
    "workflow_bindings.py",
    "workflow_methods.py",
    "source_refs.py",
)


def method_paths() -> set[Path]:
    """Keep the former workflow.py gate over its full implementation."""
    files = {_WORKFLOW / name for name in _SHARED}
    files.add(Path(project_inputs.__file__).resolve())
    for package in ("workflow_validation", "workflow_execution", "workflow_verification"):
        folder = _WORKFLOW / package
        files.add(folder / "__init__.py")
        files.update(folder.glob("*.py"))
    return files


def bim_method_paths(task: dict) -> set[Path]:
    """Resolve the source-plan methods without loading authoring engines."""
    if task["kind"] not in BIM_TASKS:
        return set()
    names = ("bim.py", "concept_spaces.py", "ifc_concept_spaces.py", "box_geometry.py", "circular_geometry.py")
    if "concept_layout" in task or task["kind"] == "concept_facade":
        names += ("concept_layout.py", "thermal_binding.py", "thermal_geometry.py", "thermal_windows.py")
    if task["kind"] == "concept_facade":
        names += ("concept_facade.py",)
    return {module_source(name).resolve() for name in names}
