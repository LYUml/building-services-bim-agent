"""Floor network layout, placement and native connections."""

from typing import Any

from .session import READ, WRITE, Session


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=WRITE)
    def bsa_review_revit_hvac_placement(
        floor_export: str,
        placement: str,
        out: str,
        tolerance_m: float,
        model: str | None = None,
        mapping: str | None = None,
    ) -> dict[str, Any]:
        """Review VAV and terminal placement coordinates, floor outlines and optional saved RVT family mapping."""
        return invoke(
            "bsa.revit_hvac_placement.run",
            local(floor_export),
            local(placement),
            local(out),
            tolerance_m,
            model=local(model) if model else None,
            mapping=local(mapping) if mapping else None,
        )

    @server.tool(annotations=WRITE)
    def bsa_prepare_native_floor_graph(
        action: str, model: str, link: str, out: str, plan: str | None = None
    ) -> dict[str, Any]:
        """Prepare a manual Revit Dynamo operation for the selected host copy and loaded architectural link."""
        return invoke(
            "bsa.revit_floor.graph",
            local(model),
            local(link),
            local(out),
            action=action,
            plan=local(plan) if plan else None,
        )

    @server.tool(annotations=WRITE)
    def bsa_plan_native_floor_branches(
        inventory: str,
        model: str,
        brief: str,
        mapping: str,
        out: str,
        placement_input: str | None = None,
        library: str | None = None,
        project: str | None = None,
    ) -> dict[str, Any]:
        """Plan two-outlet VAV branches from linked rooms and target duties. Supply a library and stable project key to test independent diffuser layouts."""
        runtime = host.options.get("module_runtime") or {}
        return invoke(
            "bsa.floor_branches.plan",
            local(inventory),
            local(model),
            local(brief),
            local(mapping),
            local(out),
            upstream=runtime.get("upstream"),
            deps=runtime.get("deps"),
            placement_input=local(placement_input) if placement_input else None,
            library=local(library) if library else None,
            project=project,
        )

    @server.tool(annotations=READ)
    def bsa_check_native_floor(inventory: str, reopened: str, brief: str, model: str) -> dict[str, Any]:
        """Check native device hosts, downstream connections, sizes, airflow and preservation against a saved RVT."""
        return invoke(
            "bsa.floor_network_check.check", local(inventory), local(reopened), local(brief), local(model)
        )

    @server.tool(annotations=WRITE)
    def bsa_draw_native_floor_sheet(
        inventory: str, reopened: str, brief: str, model: str, out: str
    ) -> dict[str, Any]:
        """Draw the reopened supply network, actual duct sizes, terminal duties and native setting-out in CAD."""
        return invoke(
            "bsa.floor_network_sheet.run",
            local(inventory),
            local(reopened),
            local(brief),
            local(model),
            local(out),
            autocad=host.options.get("autocad"),
        )

    @server.tool(annotations=WRITE)
    def bsa_connect_revit_terminal(review: str, route: str, model: str, out: str) -> dict[str, Any]:
        """Create a reviewed air terminal and a straight duct on the active project RVT working copy. Re-read both connectors."""
        return invoke(
            "bsa.revit_terminal_link.run", local(review), local(route), local(model), local(out), host.horizun
        )

    @server.tool(annotations=READ)
    def bsa_verify_revit_terminal(
        review: str, route: str, model: str, out: str, saved_model: str | None = None
    ) -> dict[str, Any]:
        """Read the positioned terminal, duct, sizes and physical connector in the active native issue."""
        return invoke(
            "bsa.revit_terminal_link.run",
            local(review),
            local(route),
            local(model),
            local(out),
            host.horizun,
            verify=True,
            saved_model=local(saved_model) if saved_model else None,
        )

    @server.tool(annotations=READ)
    def bsa_verify_revit_route_schedule(manifest: str) -> dict[str, Any]:
        """Replay hash-bound Revit route and native schedule captures in the selected project."""
        return invoke("bsa.revit_route_schedule.run", local(manifest))
