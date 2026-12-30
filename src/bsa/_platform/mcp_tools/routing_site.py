"""Prepare and replay only the site graph. No automatic design approval."""

from typing import Any, Literal

from ..routing_site import ADAPTERS
from .session import READ, WRITE, Session

Adapter = Literal[*ADAPTERS]


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=WRITE)
    def bsa_create_routing_site(
        source: str, out: str, brief: str, adapter: Adapter, occupied: str | None = None
    ) -> dict[str, Any]:
        """Measure a building and produce connection alternatives, route graph and conditional crossings. Optionally reserve measured exchange JSON assets. Inspect inaccessible rooms and unverified heights."""
        return invoke(
            "bsa.routing_review.run",
            local(source),
            local(out),
            brief=local(brief),
            adapter=adapter,
            occupied=local(occupied) if occupied is not None else None,
        )

    @server.tool(annotations=READ)
    def bsa_verify_routing_site(
        source: str, run_dir: str, brief: str, adapter: Adapter, occupied: str | None = None
    ) -> dict[str, Any]:
        """Remeasure the original building and check a routing graph and its schedules without modifying them. Resupply the occupied exchange file if used."""
        return invoke(
            "bsa.routing_review.verify",
            local(source),
            local(run_dir),
            brief=local(brief),
            adapter=adapter,
            occupied=local(occupied) if occupied is not None else None,
        )
