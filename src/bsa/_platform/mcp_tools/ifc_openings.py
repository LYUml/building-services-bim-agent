"""Author, inspect and check IFC service openings."""

from typing import Any

from .session import READ, WRITE, Session


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=WRITE)
    def bsa_author_ifc_openings(
        source: str, requests: str, out: str, native_sheets: bool = False
    ) -> dict[str, Any]:
        """Cut issued pipe/duct wall openings in a new IFC4 and produce the setting-out CSV and editable elevations. Optional DWG/PDF requires host AutoCAD."""
        autocad = host.options.get("autocad") if native_sheets else None
        if native_sheets and autocad is None:
            raise ValueError("Native sheets require host AutoCAD")
        return invoke("bsa.ifc_openings.run", local(source), local(requests), local(out), autocad=autocad)

    @server.tool(annotations=READ)
    def bsa_inspect_ifc_openings(source: str, requests: str, out: str) -> dict[str, Any]:
        """Reopen an issued IFC, measure the actual wall cuts and per-side clearance, and verify the schedule and editable elevations."""
        return invoke("bsa.ifc_openings.inspect", local(source), local(requests), local(out))

    @server.tool(annotations=READ)
    def bsa_section_ifc_openings(
        source: str, requests: str, issue: str, tolerance_mm: float
    ) -> dict[str, Any]:
        """Reopen the saved IFC files with web-ifc and check through-opening contours at three wall depths."""
        return invoke(
            "bsa.ifc_opening_sections.check",
            local(source),
            local(requests),
            local(issue),
            tolerance_mm=tolerance_mm,
            runtime=host.web_ifc_runtime,
        )

    @server.tool(annotations=WRITE)
    def bsa_audit_opening_ids(source: str, requests: str, issue: str, out: str) -> dict[str, Any]:
        """Generate the issued-pair IDS and run IfcTester on the saved opening issue."""
        return invoke("bsa.ifc_opening_ids.run", local(source), local(requests), local(issue), local(out))
