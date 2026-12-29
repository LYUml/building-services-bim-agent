"""Model exchange operations. Hosts and adapter code stay outside document control."""

from typing import Any, Literal

from .session import READ, WRITE, Session

Source = Literal["exchange", "dxf", "moosas", "blender", "ifc", "revit"]
Target = Literal["exchange", "dxf", "moosas", "blender", "ifc"]


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=WRITE)
    def bsa_read_model(
        source: str,
        out: str,
        adapter: Source,
        frame: str,
        brief: str | None = None,
    ) -> dict[str, Any]:
        """Normalize a saved model or Revit receipt folder. Optionally check a separate air schedule."""
        return invoke(
            "bsa.model_exchange.run",
            local(source),
            local(out),
            adapter=adapter,
            frame=frame,
            brief=local(brief) if brief is not None else None,
        )

    @server.tool(annotations=WRITE)
    def bsa_convert_model(
        source: str,
        out: str,
        adapter: Source,
        target: Target,
        frame: str,
        brief: str | None = None,
    ) -> dict[str, Any]:
        """Write a fresh engineering exchange, reopen it and compare identities, geometry and duties."""
        return invoke(
            "bsa.model_exchange.run",
            local(source),
            local(out),
            adapter=adapter,
            target=target,
            frame=frame,
            brief=local(brief) if brief is not None else None,
        )

    @server.tool(annotations=READ)
    def bsa_verify_model_exchange(
        source: str,
        run_dir: str,
        adapter: Source,
        frame: str,
        target: Target | None = None,
        brief: str | None = None,
    ) -> dict[str, Any]:
        """Reread both files and replay an inspection or conversion using the original selected inputs."""
        return invoke(
            "bsa.model_exchange.verify",
            local(source),
            local(run_dir),
            adapter=adapter,
            target=target,
            frame=frame,
            brief=local(brief) if brief is not None else None,
        )

    @server.tool(annotations=WRITE)
    def bsa_create_model_plan(
        source: str, out: str, adapter: Source, frame: str, brief: str | None = None, sheet: str | None = None
    ) -> dict[str, Any]:
        """Draw an A3 air coordination plan and schedule from saved observations. No issue approval."""
        return invoke(
            "bsa.plan_review.run",
            local(source),
            local(out),
            sheet=local(sheet) if sheet is not None else None,
            adapter=adapter,
            frame=frame,
            brief=local(brief) if brief is not None else None,
        )

    @server.tool(annotations=READ)
    def bsa_verify_model_plan(
        source: str,
        run_dir: str,
        adapter: Source,
        frame: str,
        brief: str | None = None,
        sheet: str | None = None,
    ) -> dict[str, Any]:
        """Regenerate the air plan from source and check CAD entities, scale, PDF and duty schedule."""
        return invoke(
            "bsa.plan_review.verify",
            local(source),
            local(run_dir),
            sheet=local(sheet) if sheet is not None else None,
            adapter=adapter,
            frame=frame,
            brief=local(brief) if brief is not None else None,
        )
