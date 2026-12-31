"""Closed input and evidence primitives shared across engineering services."""

from .boundary import Boundary

COMPONENTS = (
    Boundary("project inputs", ("bsa.project_inputs",)),
    Boundary("workspace paths", ("bsa.workspace",)),
    Boundary("source references", ("bsa.source_refs", "bsa.workspace")),
    Boundary("issue files", ("bsa.issue_files", "bsa.source_refs", "bsa.workspace")),
)
