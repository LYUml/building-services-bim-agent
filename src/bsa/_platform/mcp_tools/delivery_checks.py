"""Independent archive, drawing and terminal checks."""

from typing import Any

from pydantic import BaseModel, ConfigDict

from .session import READ, WRITE, Session


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=READ)
    def bsa_verify_delivery_archive(archive: str, manifest: str) -> dict[str, Any]:
        """Verify exact ZIP member paths and SHA-256 hashes without extracting files."""
        return invoke("bsa.delivery_archive.verify_archive", local(archive), local(manifest))

    class DuctLabelLayers(BaseModel):
        model_config = ConfigDict(extra="forbid", strict=True)
        centreline_layers: list[str]
        label_layers: list[str]
        endpoint_tolerance_m: float
        label_tolerance_m: float

    @server.tool(annotations=READ)
    def bsa_verify_duct_flow_labels(
        drawing: str, source: str, binding: str | DuctLabelLayers
    ) -> dict[str, Any]:
        """Check saved duct airflow callouts against source terminal duties and directed sections. Use a reopened DXF for DWG review. Supply a binding file or inline layer names and justified metre tolerances. Inline discovery returns a hash-bound replay binding."""
        selection = local(binding) if isinstance(binding, str) else binding.model_dump()
        return invoke("bsa.duct_flow_labels.run", local(drawing), local(source), selection)

    @server.tool(annotations=READ)
    def bsa_verify_three_phase_contacts(project: str, study: str, drawing: str) -> dict[str, Any]:
        """Check bus contacts in a saved electrical schematic DXF against its study."""
        return invoke("bsa.three_phase_drawing.verify_contacts", local(project), local(study), local(drawing))

    @server.tool(annotations=WRITE)
    def bsa_verify_terminal_connections(
        plan: str,
        workflow: str,
        native_task: str,
        out: str,
        supply_layer: str,
        vav_layer: str,
        terminal_layer: str,
        flex_layer: str,
    ) -> dict[str, Any]:
        """Check saved terminal connections from verified workflow ancestry and write a fresh report."""
        return invoke(
            "bsa.air_terminal_review.review",
            local(plan),
            local(workflow),
            native_task,
            local(out),
            supply_layer=supply_layer,
            vav_layer=vav_layer,
            terminal_layer=terminal_layer,
            flex_layer=flex_layer,
        )
