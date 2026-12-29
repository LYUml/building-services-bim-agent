"""Pressure evidence, fitting data and network delivery."""

from typing import Annotated, Any

from pydantic import Field

from .session import READ, WRITE, Session


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=WRITE)
    def bsa_run_pressure_evidence_ledger(source: str, out: str) -> dict[str, Any]:
        """Reconcile existing native fitting evidence per outlet and map missing numerical data. No new loss coefficients or fan-duty acceptance."""
        return invoke("bsa.pressure_ledger_access.run", local(source), local(out))

    @server.tool(annotations=READ)
    def bsa_inspect_pressure_evidence_ledger(out: str) -> dict[str, Any]:
        """Independently reconstruct a pressure ledger from original native/source evidence; return exact record identity for bounded reads."""
        return invoke("bsa.pressure_ledger_access.inspect", local(out))

    @server.tool(annotations=READ)
    def bsa_list_pressure_evidence_gaps(
        out: str,
        record_sha256: str,
        offset: Annotated[int, Field(strict=True, ge=0)] = 0,
        limit: Annotated[int, Field(strict=True, ge=1, le=20)] = 20,
    ) -> dict[str, Any]:
        """Page numerical pressure gaps by affected-outlet coverage using the inspected ledger hash. Coverage is not hydraulic criticality."""
        return invoke("bsa.pressure_ledger_access.list_gaps", local(out), record_sha256, offset, limit)

    @server.tool(annotations=READ)
    def bsa_read_outlet_pressure_evidence(
        out: str, record_sha256: str, outlet_port_guid: str
    ) -> dict[str, Any]:
        """Read one exact outlet's signed partial contributions, missing numerical paths and global unresolved engineering scope. Not complete fan pressure."""
        return invoke("bsa.pressure_ledger_access.read_outlet", local(out), record_sha256, outlet_port_guid)

    @server.tool(annotations=WRITE)
    def bsa_run_tagged_network_delivery(delivery: str, schedule: str, out: str) -> dict[str, Any]:
        """Place all model tags, generate/reopen DWG and plot PDF, then replay source review. Existing delivery/schedule required; host fixes AutoCAD. No engineering approval."""
        if host.options.get("autocad") is None:
            raise ValueError("Explicit host AutoCAD startup configuration required")
        return invoke(
            "bsa.tag_delivery_access.run",
            local(delivery),
            local(schedule),
            local(out),
            host.options["autocad"],
        )

    @server.tool(annotations=READ)
    def bsa_inspect_tagged_network_delivery(out: str) -> dict[str, Any]:
        """Independently replay the complete tagged native delivery package and return pinned DWG/PDF paths for actual page inspection. No design approval."""
        return invoke("bsa.tag_delivery_access.inspect", local(out))

    @server.tool(annotations=WRITE)
    def bsa_run_native_network_delivery(
        source: str, out: str, scale: Annotated[float, Field(strict=True, gt=0)] | None = None
    ) -> dict[str, Any]:
        """Compose verified source-native projection, review layout and actual DWG/PDF delivery. AutoCAD is fixed at host startup; visual/engineering acceptance remains pending."""
        if host.options.get("autocad") is None:
            raise ValueError("Explicit host AutoCAD startup configuration required")
        return invoke(
            "bsa.network_analysis_access.run_delivery",
            local(source),
            local(out),
            host.options["autocad"],
            scale=scale,
        )

    @server.tool(annotations=READ)
    def bsa_inspect_native_network_delivery(out: str) -> dict[str, Any]:
        """Independently reconstruct native contours/layout, native re-export and actual PDF calibration. Return pinned output paths for page rendering; no design approval."""
        return invoke("bsa.network_analysis_access.inspect_delivery", local(out))

    @server.tool(annotations=READ)
    def bsa_list_native_fitting_requests(
        out: str,
        record_sha256: str,
        offset: Annotated[int, Field(strict=True, ge=0)] = 0,
        limit: Annotated[int, Field(strict=True, ge=1, le=20)] = 20,
        status: str | None = None,
    ) -> dict[str, Any]:
        """Page saved fitting requests using the exact inspected record SHA256. Reads saved bytes only, not fresh engineering/source verification."""
        return invoke(
            "bsa.network_analysis_access.list_requests", local(out), record_sha256, offset, limit, status
        )

    @server.tool(annotations=READ)
    def bsa_read_native_fitting_request(
        out: str, record_sha256: str, product_guid: str, inlet_port_guid: str, outlet_port_guid: str
    ) -> dict[str, Any]:
        """Read one exact directed path's native quantities, missing evidence, recorded table result and separate straight study. Requires inspected record identity."""
        return invoke(
            "bsa.network_analysis_access.read_request",
            local(out),
            record_sha256,
            product_guid,
            inlet_port_guid,
            outlet_port_guid,
        )

    @server.tool(annotations=WRITE)
    def bsa_run_native_network_analysis(source: str, out: str) -> dict[str, Any]:
        """Replay an existing source-bound native network and calculate inherited flows/straight friction. No model or source overrides."""
        return invoke("bsa.network_analysis_access.run_network", local(source), local(out))

    @server.tool(annotations=WRITE)
    def bsa_run_native_fitting_analysis(analysis: str, basis: str, out: str) -> dict[str, Any]:
        """Apply explicit source tables to verified native analysis and record separate transition end-straight studies. No complete fan pressure acceptance."""
        return invoke("bsa.network_analysis_access.run_fittings", local(analysis), local(basis), local(out))

    @server.tool(annotations=READ)
    def bsa_inspect_native_network_analysis(out: str) -> dict[str, Any]:
        """Independently replay source/native correspondence and return compact artifact identity and unresolved scope."""
        return invoke("bsa.network_analysis_access.inspect", local(out), "network")

    @server.tool(annotations=READ)
    def bsa_inspect_native_fitting_analysis(out: str) -> dict[str, Any]:
        """Independently replay native/table/source correspondence. Integrity success does not approve engineering design."""
        return invoke("bsa.network_analysis_access.inspect", local(out), "fittings")
