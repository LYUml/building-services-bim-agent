"""Audited artifacts, page images and delivery reviews."""

from typing import Annotated, Any

from mcp.types import CallToolResult
from pydantic import Field

from .pages import page_result
from .session import READ, WRITE, Session


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=READ)
    def bsa_artifact_index(plan: str, out: str) -> dict[str, Any]:
        """Audit source-bound workflow and list recorded artifacts. Pending engineering review remains pending."""
        return invoke("bsa.artifact_access.index", local(plan), local(out))

    @server.tool(annotations=READ)
    def bsa_read_artifact(plan: str, out: str, artifact: str, workflow_sha256: str) -> dict[str, Any]:
        """Read one recorded artifact, at most 2 MiB, bound to the inspected workflow hash. UTF-8 or base64; never design approval."""
        return invoke("bsa.artifact_access.read", local(plan), local(out), artifact, workflow_sha256)

    @server.tool(annotations=WRITE)
    def bsa_render_artifact_page(
        plan: str,
        out: str,
        artifact: str,
        workflow_sha256: str,
        page: Annotated[int, Field(strict=True, ge=1)],
        target: str,
        max_side: Annotated[int, Field(strict=True, ge=512, le=2560)] = 2048,
    ) -> CallToolResult:
        """Render one source-audited recorded PDF page for actual visual inspection. Fresh target only; no automatic visual acceptance."""
        folder = local(target)
        with host.lock:
            result = invoke(
                "bsa.artifact_access.render_page",
                local(plan),
                local(out),
                artifact,
                workflow_sha256,
                page,
                folder,
                renderer=host.pdftoppm,
                max_side=max_side,
            )
            return page_result(folder, result)

    @server.tool(annotations=WRITE)
    def bsa_delivery_template(plan: str, out: str, review: str) -> dict[str, Any]:
        """Create a separate fresh source-bound review. All requirements start pending; actual inspection is required before recording findings."""
        target = local(review)
        if target.suffix.lower() != ".json":
            raise ValueError("JSON review required")
        return invoke("bsa.delivery.template", local(plan), local(out), target)

    @server.tool(annotations=READ)
    def bsa_assess_delivery(plan: str, out: str, review: str) -> dict[str, Any]:
        """Assess explicit source-bound findings, cited artifacts and Boolean facts. Preserve failed/pending tasks; never certify whole-design acceptance."""
        return invoke("bsa.delivery.assess", local(plan), local(out), local(review))
