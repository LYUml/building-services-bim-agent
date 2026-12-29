"""Issue or replay a linked glazing set using project data and the trusted local hosts."""

from typing import Any

from .session import READ, WRITE, Session


def register(server, host: Session):
    def options(frame, sheet, study, scenario, annual, epw):
        def path(value):
            return host.local(value) if value is not None else None

        return dict(
            frame=frame,
            sheet=path(sheet),
            study=path(study),
            scenario=path(scenario),
            annual=annual,
            epw=path(epw),
        )

    @server.tool(annotations=WRITE)
    def bsa_create_glazing_set(
        source: str,
        frame: str,
        out: str,
        sheet: str | None = None,
        study: str | None = None,
        scenario: str | None = None,
        annual: bool = False,
        epw: str | None = None,
    ) -> dict[str, Any]:
        """Draw room plans and glass elevations. Optional study and scenario must replay with the original annual flag and weather."""
        return host.invoke(
            "bsa.glazing_review.run",
            host.local(source),
            host.local(out),
            **options(frame, sheet, study, scenario, annual, epw),
        )

    @server.tool(annotations=READ)
    def bsa_verify_glazing_set(
        source: str,
        frame: str,
        run_dir: str,
        sheet: str | None = None,
        study: str | None = None,
        scenario: str | None = None,
        annual: bool = False,
        epw: str | None = None,
    ) -> dict[str, Any]:
        """Reopen the measured source, replay any study, then verify the glazing set and sheet links."""
        return host.invoke(
            "bsa.glazing_review.verify",
            host.local(source),
            host.local(run_dir),
            **options(frame, sheet, study, scenario, annual, epw),
        )
