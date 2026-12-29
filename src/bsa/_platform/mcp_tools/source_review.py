"""Page rendering, visual transcription and source review."""

from typing import Annotated, Any

from mcp.types import CallToolResult
from pydantic import Field

from .pages import page_result
from .session import READ, WRITE, Session


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=WRITE)
    def bsa_render_source_page(
        source: str,
        page: Annotated[int, Field(strict=True, ge=1)],
        out: str,
        max_side: Annotated[int, Field(strict=True, ge=512, le=2560)] = 2048,
    ) -> CallToolResult:
        """Return an actual PDF page image plus pinned source/page metadata. Rendering never clears extraction or engineering review. Poppler is host-configured."""
        folder = local(out)
        with host.lock:
            result = invoke(
                "bsa.source_page.run", local(source), page, folder, renderer=host.pdftoppm, max_side=max_side
            )
            return page_result(folder, result)

    @server.tool(annotations=WRITE)
    def bsa_prepare_visual_transcription(
        source: str, pages: list[dict], sidecar: str, target: str
    ) -> dict[str, Any]:
        """Bind explicit literal host transcription to every actual rendered page and create a blocked source scaffold. No OCR confidence or review waiver."""
        return invoke("bsa.visual_transcription.prepare", local(source), pages, local(sidecar), local(target))

    @server.tool(annotations=WRITE)
    def bsa_review_source_plan(plan: str, notes: dict, out: str) -> dict[str, Any]:
        """Apply explicit source-inspection notes to every nonblocking extraction issue on a fresh manual scaffold. Preserve requirements/gaps and original ancestry; engineering interpretation stays pending."""
        return invoke("bsa.source_review.run", local(plan), notes, local(out))

    @server.tool(annotations=READ)
    def bsa_reference_catalogue(
        kind: str = "all",
        query: str = "",
        offset: Annotated[int, Field(strict=True, ge=0)] = 0,
        limit: Annotated[int, Field(strict=True, ge=1, le=50)] = 20,
    ) -> dict[str, Any]:
        """List paginated committed docs/contracts/examples/regulation JSON references. Synthetic examples are not project facts or verified capabilities. Read returned immutable resource URIs."""
        return invoke("bsa.reference_library.catalogue", kind, query, offset, limit)
