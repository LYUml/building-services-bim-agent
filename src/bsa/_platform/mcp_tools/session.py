"""One project, runtime configuration and worker lock per server instance."""

import threading
from dataclasses import dataclass, field
from pathlib import Path

from mcp.types import ToolAnnotations

from .. import worker_transport, workspace
from ..host_runtime import OPTIONS

READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class Session:
    options: dict = field(default_factory=dict)
    pdftoppm: Path | None = None
    report_font: Path | None = None
    fds_release: Path | None = None
    web_ifc_runtime: Path | None = None
    cadquery_python: Path | None = None
    horizun: Path | None = None
    revit: Path | None = None
    pyrevit_runner: Path | None = None
    selected: Path | None = field(init=False, default_factory=workspace.project_root)
    root: Path = field(init=False)
    lock: threading.RLock = field(init=False, default_factory=threading.RLock)

    def __post_init__(self):
        if set(self.options) - OPTIONS:
            raise ValueError("Supported explicit host runtime options required")
        root = (self.selected or workspace.ROOT / "runs").resolve()
        if workspace.protected(root):
            raise ValueError("Read-only history cannot contain server data")
        if self.selected is None:
            root.mkdir(parents=True, exist_ok=True)
        if not root.is_dir():
            raise ValueError("Existing project root or repository runs directory required")
        object.__setattr__(self, "root", root)

    @property
    def has_revit(self) -> bool:
        return bool(self.revit and self.pyrevit_runner)

    @property
    def has_revit_and_autocad(self) -> bool:
        return self.has_revit and bool(self.options.get("autocad"))

    def local(self, value: str) -> Path:
        if workspace.project_root() != self.selected:
            raise ValueError("Host workspace changed; restart with explicit project selection")
        if not isinstance(value, str) or not value.strip() or Path(value).is_absolute():
            raise ValueError("Project-relative path required")
        path = (self.root / value).resolve()
        if path == self.root or not path.is_relative_to(self.root):
            raise ValueError("Path escapes selected project")
        if not workspace.allowed(path):
            raise ValueError("Path is outside permitted workspace or in read-only history")
        return path

    def invoke(self, operation: str, *args, **kwargs):
        # Multi-step tools hold this same reentrant lock across worker calls.
        with self.lock:
            return worker_transport.invoke(operation, args, kwargs, cwd=workspace.ROOT)
