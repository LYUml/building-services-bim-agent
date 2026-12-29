"""Host-only setup. This interface checks existing installations."""

from typing import Any

from .session import READ, Session


def register(server, host: Session):
    invoke = host.invoke

    @server.tool(annotations=READ)
    def bsa_moosas_status() -> dict[str, Any]:
        """Verify the local MOOSAS runtime against its installation receipt. No download or plugin activation."""
        return invoke("bsa.moosas_runtime.status")
