"""Screen and replay sourced pump catalogue options."""

from typing import Any

from .session import READ, WRITE, Session


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=WRITE)
    def bsa_recover_pump_catalogue(
        plan: str,
        original_run: str,
        task: str,
        catalogue: str,
        target: str,
        out: str,
        electrical_task: str | None = None,
    ) -> dict[str, Any]:
        """Screen explicit supplied curves for a ready failed original pump, optionally inherit original downstream electrical constraints, then rerun the full unchanged-target plan. No manufacturer discovery or approval."""
        return invoke(
            "bsa.pump_catalogue_iteration.run",
            local(plan),
            local(original_run),
            task,
            local(catalogue),
            local(target),
            local(out),
            electrical_task=electrical_task,
            execute_options=host.options,
        )

    @server.tool(annotations=READ)
    def bsa_verify_pump_recovery(out: str) -> dict[str, Any]:
        """Reconstruct original failure, candidate ranking, source and complete pump recovery correspondence. Does not approve a design."""
        return invoke("bsa.pump_catalogue_iteration.verify", local(out))
