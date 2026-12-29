"""FDS and OpenFOAM evidence."""

from typing import Annotated, Any

from pydantic import Field

from .session import READ, WRITE, Session


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=READ)
    def bsa_verify_fds_temperature_probe(out: str) -> dict[str, Any]:
        """Reconcile saved FDS evidence without executing the engine."""
        return invoke("bsa.fds_temperature.verify", local(out))

    @server.tool(annotations=WRITE)
    def bsa_review_openfoam_history(
        manifest: str, output: str, window: Annotated[int, Field(strict=True, ge=2)] = 200
    ) -> dict[str, Any]:
        """Review one saved OpenFOAM steady segment and write a fresh project-local report."""
        if host.selected is None:
            raise ValueError("Explicit host BSA_PROJECT_ROOT required")
        return invoke(
            "bsa.openfoam_history.review_project",
            local(manifest).relative_to(host.root).as_posix(),
            local(output).relative_to(host.root).as_posix(),
            window=window,
        )

    @server.tool(annotations=READ)
    def bsa_verify_openfoam_history(
        manifest: str, report: str, window: Annotated[int, Field(strict=True, ge=2)] = 200
    ) -> dict[str, Any]:
        """Reconstruct a saved OpenFOAM steady history review without writing files."""
        if host.selected is None:
            raise ValueError("Explicit host BSA_PROJECT_ROOT required")
        return invoke(
            "bsa.openfoam_history.verify_project",
            local(manifest).relative_to(host.root).as_posix(),
            local(report).relative_to(host.root).as_posix(),
            window=window,
        )

    @server.tool(annotations=WRITE)
    def bsa_review_openfoam_pressure(manifest: str, output: str) -> dict[str, Any]:
        """Review saved pressure differences over declared physical-time windows without running OpenFOAM."""
        if host.selected is None:
            raise ValueError("Explicit host BSA_PROJECT_ROOT required")
        return invoke(
            "bsa.openfoam_transient.review_pressure_project",
            local(manifest).relative_to(host.root).as_posix(),
            local(output).relative_to(host.root).as_posix(),
        )

    @server.tool(annotations=READ)
    def bsa_verify_openfoam_pressure(manifest: str, report: str) -> dict[str, Any]:
        """Reconstruct saved physical-time pressure statistics and verify a report in place."""
        if host.selected is None:
            raise ValueError("Explicit host BSA_PROJECT_ROOT required")
        return invoke(
            "bsa.openfoam_transient.verify_pressure_project",
            local(manifest).relative_to(host.root).as_posix(),
            local(report).relative_to(host.root).as_posix(),
        )

    @server.tool(annotations=WRITE)
    def bsa_run_fds_temperature_probe(source: str, out: str) -> dict[str, Any]:
        """Run a pinned temperature case using the host-configured Windows FDS release."""
        if host.fds_release is None:
            raise ValueError("Explicit host FDS release configuration required")
        return invoke("bsa.fds_temperature.run", host.fds_release, local(source), local(out))
