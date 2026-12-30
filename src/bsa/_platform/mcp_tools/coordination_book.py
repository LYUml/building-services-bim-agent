"""Create and independently replay a coordinated air-services drawing set."""

from typing import Any

from .session import READ, WRITE, Session


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=WRITE)
    def bsa_create_coordination_book(
        source: str, out: str, sheet: str | None = None, solids: bool = False
    ) -> dict[str, Any]:
        """Reopen a six-file coordinated IFC directory to create separate A3 sheets, air schedules and service access checks. Use solids for the extra native 3D comparison. Keep HOLD findings open."""
        return invoke(
            "bsa.coordination_book.run",
            local(source),
            local(out),
            sheet=local(sheet) if sheet is not None else None,
            solids=solids,
        )

    @server.tool(annotations=READ)
    def bsa_verify_coordination_book(
        source: str, run_dir: str, sheet: str | None = None, solids: bool = False
    ) -> dict[str, Any]:
        """Reopen the original combined IFC and verify every saved DXF, PDF, link and register. Supply the same sheet and solid-check options as the issue."""
        return invoke(
            "bsa.coordination_book.verify",
            local(source),
            local(run_dir),
            sheet=local(sheet) if sheet is not None else None,
            solids=solids,
        )
