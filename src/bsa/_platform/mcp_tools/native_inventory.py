"""DWG and RVT inventory and native reopen checks."""

from typing import Annotated, Any

from pydantic import Field

from .session import READ, WRITE, Session


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=WRITE)
    def bsa_prepare_revit_pipe(inventory: str, model: str, basis: str, out: str) -> dict[str, Any]:
        """Prepare a source-bound pipe request in a repository-local project. Writes JSON without starting Revit."""
        return invoke(
            "bsa.revit_request.prepare",
            local(inventory),
            local(model),
            local(basis),
            local(out),
            scope=host.root,
        )

    @server.tool(annotations=READ)
    def bsa_read_revit_file_metadata(
        source: str, engine_release: Annotated[int, Field(strict=True, gt=0)] | None = None
    ) -> dict[str, Any]:
        """Read the release and worksharing flags from saved RVT bytes without opening Revit."""
        return invoke("bsa.revit_file_metadata.inspect", local(source), engine_release)

    @server.tool(annotations=WRITE)
    def bsa_read_dwg_inventory(source: str, out: str, reference_dxf: str | None = None) -> dict[str, Any]:
        """Read a saved DWG, optionally compare a saved DXF reference, and write a fresh inventory JSON."""
        reference = local(reference_dxf) if reference_dxf is not None else None
        return invoke("bsa.dwg_readback.run", local(source), local(out), reference)

    @server.tool(annotations=WRITE)
    def bsa_check_revit_inventory(
        inventory: str,
        model: str,
        out: str,
        tolerance_m: Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)],
        expected_connections: str | None = None,
        automation_receipt: str | None = None,
    ) -> dict[str, Any]:
        """Diagnose saved pipe/fitting connector evidence bound to exact RVT bytes. Writes a fresh JSON report without starting Revit."""
        basis = local(expected_connections) if expected_connections is not None else None
        return invoke(
            "bsa.revit_connectivity.run",
            local(inventory),
            local(model),
            local(out),
            tolerance_m,
            expected_connections=basis,
            automation_receipt=local(automation_receipt) if automation_receipt is not None else None,
        )

    @server.tool(annotations=READ)
    def bsa_verify_revit_automation_reopen(
        write_stage: str,
        creation: str,
        authored: str,
        inventory: str,
        reopen_preparation: str,
        tolerance_m: Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)],
    ) -> dict[str, Any]:
        """Reconcile saved Automation creation and reopen evidence without starting Revit."""
        return invoke(
            "bsa.revit_automation_reopen.verify",
            local(write_stage),
            local(creation),
            local(authored),
            local(inventory),
            local(reopen_preparation),
            tolerance_m,
        )
