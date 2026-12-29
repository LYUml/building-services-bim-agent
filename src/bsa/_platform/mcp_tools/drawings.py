"""Drawing authoring, inspection and revision checks."""

from typing import Any

from .session import READ, WRITE, Session


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=WRITE)
    def bsa_draw_document(project: str, out: str) -> dict[str, Any]:
        """Author a declared general 2D document with host AutoCAD; save/reopen DWG and plot PDF. Layout/visual/engineering approval remain separate."""
        if host.options.get("autocad") is None:
            raise ValueError("Explicit host AutoCAD startup configuration required")
        return invoke(
            "bsa.drawing_access.run",
            local(project),
            local(out),
            autocad=host.options["autocad"],
            graphviz=host.options.get("graphviz"),
        )

    @server.tool(annotations=READ)
    def bsa_inspect_drawing_document(project: str, out: str) -> dict[str, Any]:
        """Reconstruct source geometry and audit saved drawing artifacts, native entities and PDF reference. Does not execute CAD or accept the design."""
        return invoke("bsa.drawing_access.inspect", local(project), local(out))

    @server.tool(annotations=WRITE)
    def bsa_crosscheck_drawing_revision(project: str, out: str, report: str) -> dict[str, Any]:
        """Verify a saved DWG revision and write a separate independent comparison with its reopened DXF."""
        return invoke(
            "bsa.drawing_access.inspect_revision_readback", local(project), local(out), local(report)
        )
