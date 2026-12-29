"""Run and verify recovery across workflow tasks."""

from typing import Any

from .session import READ, WRITE, Session


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=WRITE)
    def bsa_run_recovery(plan: str, original_run: str, policy: str, out: str) -> dict[str, Any]:
        """Process ready failed pumps and circular fan selections with explicitly sourced catalogue actions and bounded fresh diagnosis/full-plan replay. Stop on unknown or no-feasible evidence; never accept a design."""
        return invoke(
            "bsa.recovery_controller.run",
            local(plan),
            local(original_run),
            local(policy),
            local(out),
            execute_options=host.options,
        )

    @server.tool(annotations=READ)
    def bsa_verify_recovery(out: str) -> dict[str, Any]:
        """Replay controller decisions, declared policy, source pins and each independently verified pump recovery chain."""
        return invoke("bsa.recovery_controller.verify", local(out))
