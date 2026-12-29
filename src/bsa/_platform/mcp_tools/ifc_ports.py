"""IFC port inventories and BCF exchange."""

from typing import Annotated, Any

from pydantic import Field

from .session import READ, WRITE, Session


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=WRITE)
    def bsa_export_ifc_port_bcf(
        source: str,
        out: str,
        tolerance_m: Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)],
        baseline: str | None = None,
        max_port_shift_m: Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)] | None = None,
        alignment: str | None = None,
    ) -> dict[str, Any]:
        """Export saved-IFC origin gaps and owner conflicts to a new BCF archive."""
        return invoke(
            "bsa.ifc_port_bcf.run",
            local(source),
            local(out),
            tolerance_m,
            baseline=local(baseline) if baseline is not None else None,
            max_port_shift_m=max_port_shift_m,
            alignment=local(alignment) if alignment is not None else None,
        )

    @server.tool(annotations=READ)
    def bsa_verify_ifc_port_bcf(
        source: str,
        archive: str,
        tolerance_m: Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)],
        baseline: str | None = None,
        max_port_shift_m: Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)] | None = None,
        alignment: str | None = None,
    ) -> dict[str, Any]:
        """Reconstruct IFC port issues and verify an existing BCF without writing files."""
        return invoke(
            "bsa.ifc_port_bcf.verify_export",
            local(source),
            local(archive),
            tolerance_m,
            baseline=local(baseline) if baseline is not None else None,
            max_port_shift_m=max_port_shift_m,
            alignment=local(alignment) if alignment is not None else None,
        )

    @server.tool(annotations=WRITE)
    def bsa_ifc_port_inventory(
        source: str,
        out: str,
        baseline: str | None = None,
        position_tolerance_m: Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)] | None = None,
        max_port_shift_m: Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)] | None = None,
        alignment: str | None = None,
    ) -> dict[str, Any]:
        """Read saved IFC2X3/IFC4 port relationships, optionally comparing a baseline IFC."""
        previous = local(baseline) if baseline is not None else None
        return invoke(
            "bsa.ifc_port_inventory.run",
            local(source),
            local(out),
            baseline=previous,
            position_tolerance_m=position_tolerance_m,
            max_port_shift_m=max_port_shift_m,
            alignment=local(alignment) if alignment is not None else None,
        )
