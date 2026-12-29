"""Single-zone simulation and read-only checks against the pinned runtime."""

from typing import Any

from .session import READ, WRITE, Session


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=READ)
    def bsa_moosas_status() -> dict[str, Any]:
        """Verify the local MOOSAS runtime against its installation receipt. No download or plugin activation."""
        return invoke("bsa.moosas_runtime.status")

    @server.tool(annotations=WRITE)
    def bsa_run_moosas_study(
        source: str, scenario: str, frame: str, out: str, epw: str | None = None
    ) -> dict[str, Any]:
        """Simulate one isolated room with explicit assumptions. Export an annual IDF, without running EnergyPlus."""
        return invoke(
            "bsa.moosas_study.run",
            local(source),
            local(scenario),
            local(out),
            frame=frame,
            epw=local(epw) if epw is not None else None,
        )

    @server.tool(annotations=READ)
    def bsa_verify_moosas_study(
        source: str, scenario: str, frame: str, run_dir: str, epw: str | None = None
    ) -> dict[str, Any]:
        """Independently rerun a MOOSAS study and check all saved artifacts against its original inputs."""
        return invoke(
            "bsa.moosas_study.verify",
            local(source),
            local(scenario),
            local(run_dir),
            frame=frame,
            epw=local(epw) if epw is not None else None,
        )
