"""Case retrieval, admission and air-design observations."""

from typing import Any

from mcp.types import ToolAnnotations

from .session import READ, WRITE, Session


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=WRITE)
    def bsa_extract_model_case(
        model: str, out: str, project: str, rights: str, source: str, architecture: str | None = None
    ) -> dict[str, Any]:
        """Index a project IFC or RVT and optional architectural RVT. Use the same project key for all revisions and disciplines. Rights: local-authorized, host-sample or CC-BY-4.0. Source is attribution."""
        return invoke(
            "bsa.knowledge.cases.extract",
            local(model),
            local(out),
            project,
            rights,
            source,
            architecture=local(architecture) if architecture else None,
            revit=host.revit,
            runner=host.pyrevit_runner,
        )

    @server.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=True
        )
    )
    def bsa_load_public_model_case(key: str, out: str) -> dict[str, Any]:
        """Download and index one SHA-pinned community IFC. Keys: clinic-hvac, clinic-architecture, duplex-architecture, duplex-mep, esplan-architecture."""
        return invoke("bsa.knowledge.case_samples.sample", key, local(out))

    @server.tool(annotations=READ)
    def bsa_verify_model_case(case: str) -> dict[str, Any]:
        """Check source and extracted case hashes. Model observations are references only."""
        return invoke("bsa.knowledge.cases.verify", local(case))

    @server.tool(annotations=READ)
    def bsa_inspect_model_case(
        case: str, section: str = "rooms", uid: str | None = None, offset: int = 0, limit: int = 20
    ) -> dict[str, Any]:
        """Page through rooms, terminals, sheets, members, edges or exceptions. Filter terminals by room UID or edges by member UID."""
        return invoke(
            "bsa.knowledge.cases.inspect", local(case), section=section, uid=uid, offset=offset, limit=limit
        )

    @server.tool(annotations=READ)
    def bsa_audit_model_case(case: str) -> dict[str, Any]:
        """Audit case evidence. Inspect the exceptions section for each unresolved terminal."""
        return invoke("bsa.knowledge.case_quality.audit", local(case))

    @server.tool(annotations=WRITE)
    def bsa_admit_air_case(
        capture: str, brief: str, out: str, project: str, source: str, rights: str = "local-authorized"
    ) -> dict[str, Any]:
        """Admit the reviewed rooms of a saved air capture. Check published and findings. Failed or pending reviews publish nothing."""
        return invoke(
            "bsa.knowledge.case_admission.admit",
            local(capture),
            local(brief),
            local(out),
            project,
            source,
            rights,
        )

    @server.tool(annotations=READ)
    def bsa_find_model_cases(
        library: str, target: str, room: str, scope: str = "air", limit: int = 5, max_area_ratio: float = 2.0
    ) -> dict[str, Any]:
        """Rank other projects by room use and geometry. Scopes: rooms, air, supply (Revit contact and flow), reviewed (native review), layout (checked pair geometry). Recalculate duties independently."""
        return invoke(
            "bsa.knowledge.case_search.find",
            local(library),
            local(target),
            room,
            scope=scope,
            limit=limit,
            max_area_ratio=max_area_ratio,
        )

    @server.tool(annotations=READ)
    def bsa_review_air_design(brief: str, cases: list[str]) -> dict[str, Any]:
        """Review every named room and terminal, physical supply paths and sourced service space. Compare feasible native cases under common boundaries. Inspect each engineering status."""
        return invoke("bsa.air_design_review.run", local(brief), [local(case) for case in cases])

    @server.tool(annotations=WRITE)
    def bsa_capture_air_design(model: str, link: str, out: str) -> dict[str, Any]:
        """Copy the selected standalone RVT and link into a fresh case, reopen with the private Revit host and read physical ports, rooms and clearance geometry."""
        if not host.has_revit:
            raise ValueError("Configure Revit and its private runner to capture a design observation")
        return invoke(
            "bsa.air_design_capture.run",
            local(model),
            local(link),
            local(out),
            revit=host.revit,
            runner=host.pyrevit_runner,
        )
