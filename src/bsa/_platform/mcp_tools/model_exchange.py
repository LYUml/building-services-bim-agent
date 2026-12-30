"""Model exchange operations. Hosts and adapter code stay outside document control."""

from typing import Any, Literal

from ..model_adapters import ADAPTERS, TARGETS
from .session import READ, WRITE, Session

Source = Literal[*ADAPTERS]
Target = Literal[*TARGETS]


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=READ)
    def bsa_model_formats() -> dict[str, Any]:
        """List registered input and output formats, projection limits and local dependencies."""
        return invoke("bsa.model_adapters.catalogue.formats")

    @server.tool(annotations=WRITE)
    def bsa_export_model_set(
        source: str,
        out: str,
        targets: list[Target],
        frame: str,
        adapter: Source | None = None,
        brief: str | None = None,
        context: str | None = None,
        rooms: list[str] | None = None,
        target_options: str | None = None,
    ) -> dict[str, Any]:
        """Read and convert a model once. Optional rooms selects room UIDs and net glass. Supply target_options for declared envelope properties. Review source checks and omissions."""
        return invoke(
            "bsa.model_conversion.run",
            local(source),
            local(out),
            targets=targets,
            rooms=rooms,
            target_options=local(target_options) if target_options is not None else None,
            frame=frame,
            adapter=adapter,
            brief=local(brief) if brief is not None else None,
            context=local(context) if context is not None else None,
        )

    @server.tool(annotations=READ)
    def bsa_verify_model_set(
        source: str,
        run_dir: str,
        targets: list[Target],
        frame: str,
        adapter: Source | None = None,
        brief: str | None = None,
        context: str | None = None,
        rooms: list[str] | None = None,
        target_options: str | None = None,
    ) -> dict[str, Any]:
        """Reopen and verify each output. Repeat any original room UIDs and target_options path."""
        return invoke(
            "bsa.model_conversion.verify",
            local(source),
            local(run_dir),
            targets=targets,
            rooms=rooms,
            target_options=local(target_options) if target_options is not None else None,
            frame=frame,
            adapter=adapter,
            brief=local(brief) if brief is not None else None,
            context=local(context) if context is not None else None,
        )

    @server.tool(annotations=WRITE)
    def bsa_create_openstudio_envelope(source: str, out: str, frame: str) -> dict[str, Any]:
        """Translate a BSA gbXML 7.03 envelope into an editable OSM. Reopen and check surfaces, windows and materials. No simulation."""
        return invoke("bsa.envelope_review.run", local(source), local(out), frame=frame)

    @server.tool(annotations=READ)
    def bsa_verify_openstudio_envelope(source: str, run_dir: str, frame: str) -> dict[str, Any]:
        """Rebuild the gbXML envelope in isolation and verify the saved OSM, measurements and tables."""
        return invoke("bsa.envelope_review.verify", local(source), local(run_dir), frame=frame)

    @server.tool(annotations=WRITE)
    def bsa_read_model(
        source: str,
        out: str,
        adapter: Source,
        frame: str,
        brief: str | None = None,
        context: str | None = None,
    ) -> dict[str, Any]:
        """Normalize a saved model or Revit receipt folder. Optionally check a separate air schedule."""
        return invoke(
            "bsa.model_exchange.run",
            local(source),
            local(out),
            adapter=adapter,
            frame=frame,
            brief=local(brief) if brief is not None else None,
            context=local(context) if context is not None else None,
        )

    @server.tool(annotations=WRITE)
    def bsa_convert_model(
        source: str,
        out: str,
        adapter: Source,
        target: Target,
        frame: str,
        brief: str | None = None,
        context: str | None = None,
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
            context=local(context) if context is not None else None,
        )

    @server.tool(annotations=READ)
    def bsa_verify_model_exchange(
        source: str,
        run_dir: str,
        adapter: Source,
        frame: str,
        target: Target | None = None,
        brief: str | None = None,
        context: str | None = None,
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
            context=local(context) if context is not None else None,
        )

    @server.tool(annotations=WRITE)
    def bsa_create_model_plan(
        source: str,
        out: str,
        adapter: Source,
        frame: str,
        brief: str | None = None,
        context: str | None = None,
        sheet: str | None = None,
        schedules: bool = False,
        details: bool = False,
    ) -> dict[str, Any]:
        """Draw an A3 air coordination plan with optional schedules, duct details, merged PDF and CSVs. No issue approval."""
        return invoke(
            "bsa.plan_review.run",
            local(source),
            local(out),
            schedules=schedules,
            details=details,
            sheet=local(sheet) if sheet is not None else None,
            adapter=adapter,
            frame=frame,
            brief=local(brief) if brief is not None else None,
            context=local(context) if context is not None else None,
        )

    @server.tool(annotations=READ)
    def bsa_verify_model_plan(
        source: str,
        run_dir: str,
        adapter: Source,
        frame: str,
        brief: str | None = None,
        context: str | None = None,
        sheet: str | None = None,
        schedules: bool = False,
        details: bool = False,
    ) -> dict[str, Any]:
        """Check CAD entities, scale, PDF and duties. Repeat the original schedules and details options."""
        return invoke(
            "bsa.plan_review.verify",
            local(source),
            local(run_dir),
            schedules=schedules,
            details=details,
            sheet=local(sheet) if sheet is not None else None,
            adapter=adapter,
            frame=frame,
            brief=local(brief) if brief is not None else None,
            context=local(context) if context is not None else None,
        )
