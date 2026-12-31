"""Source files that implement the public workflow API for method pinning."""

from pathlib import Path

from . import project_inputs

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
