"""Numerical checks using the installed MOOSAS host. No project-supplied commands."""

from typing import Any

from .session import READ, WRITE, Session


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=WRITE)
    def bsa_review_moosas_daylight(
        source: str,
        scenario: str,
        settings: str,
        frame: str,
        out: str,
        compare: str | None = None,
        epw: str | None = None,
        sheet: str | None = None,
        map_targets: list[str] | None = None,
    ) -> dict[str, Any]:
        """Check a room's overcast daylight with nested sensors. Optionally compare a measured glazing alternative. Supply a sheet register for A3 plans. Use map_targets (exchange, ifc, blender, sketchup) for measured workplanes. Preserve HOLD results."""
        return invoke(
            "bsa.moosas_daylight.run",
            local(source),
            local(scenario),
            local(settings),
            local(out),
            frame=frame,
            compare=local(compare) if compare is not None else None,
            epw=local(epw) if epw is not None else None,
            map_targets=map_targets,
            sheet=local(sheet) if sheet is not None else None,
        )

    @server.tool(annotations=READ)
    def bsa_verify_moosas_daylight(
        source: str,
        scenario: str,
        settings: str,
        frame: str,
        run_dir: str,
        compare: str | None = None,
        epw: str | None = None,
        sheet: str | None = None,
        map_targets: list[str] | None = None,
    ) -> dict[str, Any]:
        """Regenerate daylight scenes, sensors and traces from the original sources and check saved evidence. Repeat sheet and map_targets to check all exports."""
        return invoke(
            "bsa.moosas_daylight.verify",
            local(source),
            local(scenario),
            local(settings),
            local(run_dir),
            frame=frame,
            compare=local(compare) if compare is not None else None,
            epw=local(epw) if epw is not None else None,
            map_targets=map_targets,
            sheet=local(sheet) if sheet is not None else None,
        )

    @server.tool(annotations=WRITE)
    def bsa_run_moosas_annual_daylight(
        source: str,
        scenario: str,
        settings: str,
        frame: str,
        out: str,
        compare: str | None = None,
        epw: str | None = None,
        map_targets: list[str] | None = None,
    ) -> dict[str, Any]:
        """Compute and independently check fixed-state daylight for two workplane grids and 8760 local hours. Optionally compare matching net glazing. Use map_targets (exchange, ifc, blender, sketchup) for measured workplanes. Keep HOLD results."""
        return invoke(
            "bsa.daylight_year.run",
            local(source),
            local(scenario),
            local(settings),
            local(out),
            frame=frame,
            compare=local(compare) if compare is not None else None,
            epw=local(epw) if epw is not None else None,
            map_targets=map_targets,
        )

    @server.tool(annotations=READ)
    def bsa_verify_moosas_annual_daylight(
        source: str,
        scenario: str,
        settings: str,
        frame: str,
        run_dir: str,
        compare: str | None = None,
        epw: str | None = None,
        map_targets: list[str] | None = None,
    ) -> dict[str, Any]:
        """Rerun the saved annual sunlight and illuminance study from its original inputs and compare all evidence. Repeat the original alternative and map_targets when applicable."""
        return invoke(
            "bsa.daylight_year.verify",
            local(source),
            local(scenario),
            local(settings),
            local(run_dir),
            frame=frame,
            compare=local(compare) if compare is not None else None,
            epw=local(epw) if epw is not None else None,
            map_targets=map_targets,
        )
