"""Discovery, provider dispatch, schedules and fabrication details."""

from typing import Any

from .session import READ, WRITE, Session


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=READ)
    def bsa_list_coordination_tools() -> list[dict[str, str]]:
        """Discover the BSA CLI, MCP tool and file exchanges for common engineering drawing tasks."""
        from ..coordination_tools import catalogue

        return catalogue()

    @server.tool(annotations=READ)
    def bsa_list_drawing_references() -> list[dict[str, Any]]:
        """List surveyed repositories, source maintenance boundaries, engineering entries and supporting evidence."""
        from ..drawing_upstreams import catalogue

        return catalogue()

    @server.tool(annotations=WRITE)
    def bsa_draw_lighting_results(
        pdf: str, pages: list[int], header: str, out: str, native_sheet: bool = False
    ) -> dict[str, Any]:
        """Draw an editable lighting results schedule from the selected physical report pages."""
        if native_sheet and not host.options.get("autocad"):
            raise ValueError("Configure AutoCAD for native lighting sheets")
        return invoke(
            "bsa.report_sheets.lighting",
            local(pdf),
            pages,
            header,
            local(out),
            autocad=host.options.get("autocad") if native_sheet else None,
        )

    @server.tool(annotations=WRITE)
    def bsa_draw_fan_curves(pdf: str, out: str, native_sheet: bool = False) -> dict[str, Any]:
        """Read six TCF M300 speed curves, calibrate native vector points and issue an editable sheet."""
        if native_sheet and not host.options.get("autocad"):
            raise ValueError("Configure AutoCAD for native fan sheets")
        return invoke(
            "bsa.report_sheets.fan",
            local(pdf),
            local(out),
            autocad=host.options.get("autocad") if native_sheet else None,
        )

    @server.tool(annotations=WRITE)
    def bsa_verify_terminal_product(schedule: str, out: str, native_sheet: bool = False) -> dict[str, Any]:
        """Issue HV-02 from native GRD PDFs with editable cells, source report IDs and fixed plot settings."""
        if native_sheet and not host.options.get("autocad"):
            raise ValueError("Configure AutoCAD for native product sheets")
        return invoke(
            "bsa.terminal_product.run",
            local(schedule),
            local(out),
            autocad=host.options.get("autocad") if native_sheet else None,
        )

    @server.tool(annotations=READ)
    def bsa_list_coordination_providers() -> list[dict[str, Any]]:
        """List the registered engineering providers, upstream identifiers and exchange payloads."""
        return invoke("bsa.coordination_tools.providers")

    @server.tool(annotations=WRITE)
    def bsa_run_coordination_provider(request: str, provider: str, out: str) -> dict[str, Any]:
        """Execute a registered provider on a source-bound project request and recheck its saved result."""
        return invoke(
            "bsa.coordination_tools.run_provider",
            local(request),
            provider,
            local(out),
            runtime=host.options.get("module_runtime"),
            disabled=provider in host.options.get("disabled_module_providers", []),
        )

    @server.tool(annotations=READ)
    def bsa_estimate_residential_water(
        inventory: str, config: str, catalogue: str, basis: str
    ) -> dict[str, Any]:
        """Calculate residential fixture demand and reconcile candidate tank, meter and pipe sizes with the given basis."""
        return invoke(
            "bsa.hydro_estimate.estimate",
            local(inventory),
            local(config),
            "upstream" if catalogue == "upstream" else local(catalogue),
            basis,
        )

    @server.tool(annotations=WRITE)
    def bsa_recognise_room_boundaries(request: str, out: str) -> dict[str, Any]:
        """Recognise and reopen source-bound rooms with the packaged MOOSAS geometry module."""
        runtime = host.options.get("module_runtime", {})
        return invoke(
            "bsa.coordination_tools.rooms",
            local(request),
            local(out),
            upstream=runtime.get("upstream"),
            deps=runtime.get("deps"),
            disabled=host.options.get("disabled_module_providers", []),
        )

    @server.tool(annotations=WRITE)
    def bsa_make_fitting_detail(source: str, out: str, native_sheets: bool = False) -> dict[str, Any]:
        """Create a hollow rectangle-to-round fitting, reopen its STEP and draw the measured collar sections."""
        if native_sheets and not host.options.get("autocad"):
            raise ValueError("Configure host AutoCAD for native fitting sheets")
        return invoke(
            "bsa.fitting_detail.process",
            local(source),
            local(out),
            host.cadquery_python,
            autocad=host.options.get("autocad") if native_sheets else None,
        )

    @server.tool(annotations=READ)
    def bsa_verify_fitting_detail(source: str, out: str) -> dict[str, Any]:
        """Reopen the saved CadQuery STEP and verify the editable collar-section issue against the source."""
        return invoke(
            "bsa.fitting_detail.process", local(source), local(out), host.cadquery_python, action="verify"
        )
