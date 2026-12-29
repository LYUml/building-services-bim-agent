"""Surveys, field log checks and spatial review."""

from typing import Any

from .session import WRITE, Session


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=WRITE)
    def bsa_survey_ifc_air(model: str, out: str, brief: str | None = None) -> dict[str, Any]:
        """Read IFC rooms, openings and wall evidence. Check void_review, area_review and wall_sections. Without rooms, inspect vertical_review and the floor, soffit, intrusion and coordination evidence in enclosure_review. Use needs_use cells individually. For needs_group include every select_together cell with a project use, basis and independent balance in bsa_author_air_network. Inspect paired_openings, cell exposure and unassigned_openings before thermal sizing. Use building.json only when prepared."""
        return invoke(
            "bsa.split_system.ifc_survey.run", local(model), local(out), brief=local(brief) if brief else None
        )

    @server.tool(annotations=WRITE)
    def bsa_review_air_log(record: str, mapping: str, out: str, issued: str | None = None) -> dict[str, Any]:
        """Pair same-time airflows, flag gaps and optionally check a cooling traverse against an issued model."""
        return invoke(
            "bsa.split_system.air_log.run",
            local(record),
            local(mapping),
            local(out),
            issued=local(issued) if issued else None,
        )

    @server.tool(annotations=WRITE)
    def bsa_check_split_measurements(
        model: str,
        brief: str,
        issued: str,
        measurements: str,
        out: str,
        record: str | None = None,
        mapping: str | None = None,
    ) -> dict[str, Any]:
        """Check cooling readings against reopened UIDs. HVAC Setup includes a printable field book. Use the blank template for locations or the original CSV and channel map for replay."""
        return invoke(
            "bsa.split_system.field.run",
            local(model),
            local(brief),
            local(issued),
            local(measurements),
            local(out),
            record=local(record) if record else None,
            mapping=local(mapping) if mapping else None,
        )

    @server.tool(annotations=WRITE)
    def bsa_check_routed_measurements(
        issued: str, receipt_sha256: str, out: str, record: str | None = None, mapping: str | None = None
    ) -> dict[str, Any]:
        """Read a routed room layout and retained receipt. Omit both optional arguments for a cooling traverse and channel map. Otherwise provide the original CSV record and completed mapping. Identify evidence as synthetic or instrument_export with source and clean or loaded filter_state at reset speed. Compare readings at the same timestamp. Use a new output outside the issue."""
        return invoke(
            "bsa.plant.routed_measurements.run",
            local(issued),
            receipt_sha256,
            local(out),
            record=local(record) if record else None,
            mapping=local(mapping) if mapping else None,
        )

    @server.tool(annotations=WRITE)
    def bsa_check_shared_measurements(
        issued: str, manifest_sha256: str, out: str, record: str | None = None, mapping: str | None = None
    ) -> dict[str, Any]:
        """Prepare a shared-air channel map or check timed CSV readings against the sealed transfer. Use separate logs and maps for clean filters and an explicitly modelled loaded state. Set filter_state in the map. Keep the review outside the issue."""
        return invoke(
            "bsa.plant.bank_measurements.run",
            local(issued),
            manifest_sha256,
            local(out),
            record=local(record) if record else None,
            mapping=local(mapping) if mapping else None,
        )

    @server.tool(annotations=WRITE)
    def bsa_optimize_outdoor_wind(
        model: str, brief: str, issued: str, out: str, protect_modes: bool = False
    ) -> dict[str, Any]:
        """Compare siting by opposing wind hours. Use protect_modes to prevent increases in cooling or heating separately. Reissue for native review."""
        return invoke(
            "bsa.split_system.wind_option.run",
            local(model),
            local(brief),
            local(issued),
            local(out),
            protect_modes=protect_modes,
        )

    @server.tool(annotations=WRITE)
    def bsa_review_room_air(model: str, brief: str, issued: str, out: str) -> dict[str, Any]:
        """Replay the original IFC or prepared survey. Check native paths, room and circuit assignments, plotted duty cells, comfort and annual comparisons. Save BCF issues and verify their selections."""
        return invoke("bsa.spatial_review.review.run", local(model), local(brief), local(issued), local(out))

    @server.tool(annotations=WRITE)
    def bsa_read_bcf(
        archive: str, out: str, receipt: str | None = None, ifc: str | None = None
    ) -> dict[str, Any]:
        """Summarize offline BCF topics and resolve selection references against an optional Revit receipt or IFC."""
        return invoke(
            "bsa.spatial_review.review.read_bcf",
            local(archive),
            local(out),
            receipt=local(receipt) if receipt else None,
            ifc=local(ifc) if ifc else None,
        )
