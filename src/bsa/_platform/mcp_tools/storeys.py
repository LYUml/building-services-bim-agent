"""Revit storey inventories, schedules and issue commands."""

from typing import Any

from .session import READ, WRITE, Session


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=WRITE)
    def bsa_read_revit_storey(
        model: str, pid: int, level: str, out: str, architecture: str | None = None
    ) -> dict[str, Any]:
        """Read rooms, spaces, HVAC sections and connector peers for a level in the active Revit model through native MCP. Return a local inventory and its counts and hash. Saved-file reopening is a separate check."""
        return invoke(
            "bsa.revit_storey_mcp.run",
            local(model),
            pid,
            level,
            local(out),
            architecture=architecture,
            bridge=host.horizun,
        )

    @server.tool(annotations=WRITE)
    def bsa_draw_revit_storey_schedule(
        inventory: str, model: str, out: str, native_sheet: bool = True
    ) -> dict[str, Any]:
        """Draw measured full-storey air terminal and duct schedules. Native mode reopens each DWG in AutoCAD and measures its printed scale."""
        if native_sheet and not host.options.get("autocad"):
            raise ValueError("Start the host with its installed AutoCAD Core Console for native sheets")
        return invoke(
            "bsa.storey_schedule.run",
            local(inventory),
            local(model),
            local(out),
            autocad=host.options.get("autocad") if native_sheet else None,
        )

    @server.tool(annotations=READ)
    def bsa_compare_revit_storey_connections(
        before: str, after: str, tolerance_mm: float = 0.1
    ) -> dict[str, Any]:
        """Compare two storey observations for added, missing or moved HVAC ports, reciprocal pairs and offsets. File reopening needs its own native evidence."""
        return invoke(
            "bsa.storey_connections.compare", local(before), local(after), tolerance_mm=tolerance_mm
        )

    @server.tool(annotations=WRITE)
    def bsa_issue_air_floor(order: str, models: str, out: str, prior: str | None = None) -> dict[str, Any]:
        """Issue or revise a source-bound air floor. Check the ordered change through declared supply passages and refresh RVT sheets and DWGs. Inspect duty_review for existing unknowns and the end of observed coverage."""
        if not host.has_revit_and_autocad:
            raise ValueError("The floor issue requires configured Revit, private runner and AutoCAD hosts")
        return invoke(
            "bsa.air_floor_issue.run",
            local(order),
            local(models),
            local(out),
            prior=local(prior) if prior else None,
            revit=host.revit,
            runner=host.pyrevit_runner,
            autocad=host.options["autocad"],
        )

    @server.tool(annotations=WRITE)
    def bsa_issue_residential_air(
        inventory: str, brief: str, out: str, proposal: str | None = None
    ) -> dict[str, Any]:
        """Design or check a supplied plan, author both native residential issues and reopen sheets for review."""
        if not host.has_revit_and_autocad:
            raise ValueError("Configure both native hosts and the private runner")
        return invoke(
            "bsa.residential_issue.run",
            local(inventory),
            local(brief),
            local(out),
            proposal=local(proposal) if proposal else None,
            revit=host.revit,
            runner=host.pyrevit_runner,
            autocad=host.options["autocad"],
        )
