"""Model exchange operations. Hosts and adapter code stay outside document control."""

from typing import Any, Literal

from .session import READ, WRITE, Session


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=WRITE)
    def bsa_read_model(
        source: str,
        out: str,
        adapter: Literal["exchange", "dxf", "moosas", "blender", "ifc", "revit"],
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
        adapter: Literal["exchange", "dxf", "moosas", "blender", "ifc", "revit"],
        target: Literal["exchange", "dxf", "moosas", "blender", "ifc"],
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
        adapter: Literal["exchange", "dxf", "moosas", "blender", "ifc", "revit"],
        frame: str,
        target: Literal["exchange", "dxf", "moosas", "blender", "ifc"] | None = None,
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
