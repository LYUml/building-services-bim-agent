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
    ) -> dict[str, Any]:
        """Check a room's overcast daylight with nested sensors. Optionally compare a measured glazing alternative. Retain HOLD results."""
        return invoke(
            "bsa.moosas_daylight.run",
            local(source),
            local(scenario),
            local(settings),
            local(out),
            frame=frame,
            compare=local(compare) if compare is not None else None,
            epw=local(epw) if epw is not None else None,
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
    ) -> dict[str, Any]:
        """Regenerate daylight scenes, sensors and traces from the original sources and check all saved evidence."""
        return invoke(
            "bsa.moosas_daylight.verify",
            local(source),
            local(scenario),
            local(settings),
            local(run_dir),
            frame=frame,
            compare=local(compare) if compare is not None else None,
            epw=local(epw) if epw is not None else None,
        )
