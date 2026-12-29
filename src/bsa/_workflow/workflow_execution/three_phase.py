"""Electrical studies and their source-bound cable checks and drawings."""

import json

from ..engine import ProjectError
from ..workflow_artifacts import three_phase_locations
from ..workflow_bindings import three_phase_rule_bindings
from .context import Execution, Outcome, changed, file_hashes


def three_phase(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    if not ctx.host.three_phase_python:
        return Outcome("pending", "Three-phase isolated Python runtime not supplied; adapter not executed")
    from ..three_phase_bridge import run as run_three_phase

    payload = run_three_phase(ctx.local(task["project"]), folder, ctx.host.three_phase_python)
    status = payload["status"]
    reason = payload["scope"]
    ctx.pins.three_phase[task["id"]] = file_hashes(folder)
    return Outcome(status, reason)


def three_phase_ifc_project(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    if not ctx.host.three_phase_python:
        return Outcome(
            "pending", "Three-phase isolated Python runtime not supplied; IFC-derived study not executed"
        )
    from ..three_phase_ifc_project import run as derive_three_phase

    payload = derive_three_phase(
        ctx.local(task["project"]),
        ctx.local(task["ifc"]),
        ctx.local(task["binding"]),
        folder,
        ctx.host.three_phase_python,
    )
    if (
        payload.get("derived_geometry_correspondence_pass") is not True
        or payload.get("design_accepted") is not False
        or payload.get("numerical_status") not in ("pass", "fail")
    ):
        raise ProjectError("invalid IFC-derived study result")
    status = payload["numerical_status"]
    reason = payload["scope"]
    ctx.pins.three_phase[task["id"]] = file_hashes(folder)
    return Outcome(status, reason)


def three_phase_binding(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome(
            "pending", "upstream three-phase study " + parent + " did not pass; IFC binding not executed"
        )
    if changed(ctx.pins.three_phase[parent]):
        raise ProjectError("three-phase producer artifacts changed before IFC binding")
    from ..three_phase_drawing import context as study_context
    from ..three_phase_ifc import run as check_cable_ifc

    producer = ctx.producer(parent)
    project, study_folder = three_phase_locations(ctx.root, ctx.out, producer)
    _, _, study_sources = study_context(project, study_folder)
    if task["kind"] == "three_phase_bend_limits":
        from ..cable_bend_limits import run as check_bend_limits

        payload = check_bend_limits(
            project, ctx.local(task["ifc"]), ctx.local(task["binding"]), ctx.local(task["basis"]), folder
        )
        if (
            payload.get("status") not in ("pass", "fail", "pending")
            or payload.get("manufacturer_selection_verified") is not False
        ):
            raise ProjectError("invalid bend-limit result")
    elif task["kind"] == "three_phase_cable_regulations":
        from ..cable_bend_regulations import run as check_cable_rules

        payload = check_cable_rules(
            project,
            ctx.local(task["ifc"]),
            ctx.local(task["binding"]),
            ctx.local(task["basis"]),
            ctx.local(task["pack"]),
            ctx.root / task["sources"],
            folder,
        )
        if (
            payload.get("status") not in ("pass", "fail", "pending")
            or payload.get("regulatory_compliance") != "not_established"
        ):
            raise ProjectError("invalid scoped cable-rule result")
    elif task["kind"] == "three_phase_coordination":
        from ..three_phase_coordination import run as check_coordination

        payload = check_coordination(
            project, ctx.local(task["ifc"]), ctx.local(task["binding"]), ctx.local(task["policy"]), folder
        )
        checks = payload.get("clash_checks", {})
        if (
            set(checks) != {"geometry_coverage", "no_intersections", "clearance"}
            or any((type(v) is not bool for v in checks.values()))
            or payload.get("status") != ("pass" if all(checks.values()) else "fail")
        ):
            raise ProjectError("invalid electrical coordination result")
    elif task["kind"] == "three_phase_topology":
        from ..three_phase_topology import run as check_topology

        payload = check_topology(
            project, ctx.local(task["ifc"]), ctx.local(task["binding"]), ctx.local(task["topology"]), folder
        )
        if (
            payload.get("native_port_relationships_pass") is not True
            or payload.get("logical_graph_correspondence_pass") is not True
        ):
            raise ProjectError("native electrical graph correspondence did not pass")
    else:
        payload = check_cable_ifc(project, ctx.local(task["ifc"]), ctx.local(task["binding"]), folder)
    if changed(study_sources):
        raise ProjectError("study changed during IFC binding")
    if payload.get("geometry_correspondence_pass") is not True or payload.get("design_accepted") is not False:
        raise ProjectError("invalid IFC correspondence result")
    status = (
        payload["status"]
        if task["kind"]
        in ("three_phase_bend_limits", "three_phase_coordination", "three_phase_cable_regulations")
        else "pass"
    )
    reason = payload["scope"]
    ctx.pins.three_phase_rule[task["id"]] = file_hashes(folder)
    return Outcome(status, reason)


def cable_route_drawing(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome(
            "pending", "upstream IFC-derived electrical study did not pass; route drawing not executed"
        )
    if not ctx.host.autocad:
        return Outcome("pending", "AutoCAD executable not supplied; cable route delivery not executed")
    if changed(ctx.pins.three_phase[parent]):
        raise ProjectError("three-phase producer artifacts changed before route drawing")
    for binding in three_phase_rule_bindings(ctx.plan["tasks"]):
        if binding["consumer"] == task["id"] and changed(ctx.pins.three_phase_rule[binding["check"]]):
            raise ProjectError("three-phase rule artifacts changed before route drawing")
    from ..cable_route_drawing import run as draw_route
    from ..ifc_native import run as native_route
    from ..three_phase_drawing import context as study_context

    producer = ctx.producer(parent)
    project, study_folder = three_phase_locations(ctx.root, ctx.out, producer)
    _, _, study_sources = study_context(project, study_folder)
    payload = draw_route(
        project,
        ctx.local(task["ifc"]),
        ctx.local(task["binding"]),
        ctx.local(task["settings"]),
        folder,
        obstacles=ctx.local(task["obstacles"]) if "obstacles" in task else None,
    )
    payload["native"] = native_route(
        folder / "cable-route.dxf", ctx.local(task["native_settings"]), folder / "native", ctx.host.autocad
    )
    from ..cable_route_audit import audit_saved as audit_cable

    payload["native_saved_audit"] = audit_cable(
        folder / "native/native-reopen/source-export.dxf",
        payload["cable"],
        payload["geometry"],
        payload["settings"],
        payload["obstacles"],
    )
    if changed(study_sources):
        raise ProjectError("study changed during cable route delivery")
    if (
        payload["saved_identity_and_geometry_pass"] is not True
        or payload["native"]["native_reopen_pass"] is not True
        or payload["native"]["plot"]["pdf_reference_pass"] is not True
    ):
        raise ProjectError("cable route native/plot verification did not pass")
    payload["study_sources"] = study_sources
    (folder / "workflow-drawing.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return Outcome("pass", payload["scope"] + "; actual visual/engineering review remains pending")


def three_phase_drawing(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome(
            "pending", "upstream three-phase study " + parent + " did not pass; drawing not executed"
        )
    if not ctx.host.graphviz:
        return Outcome("pending", "Graphviz executable not supplied; native three-phase drawing not executed")
    if not ctx.host.autocad:
        return Outcome("pending", "AutoCAD executable not supplied; native three-phase drawing not executed")
    if changed(ctx.pins.three_phase[parent]):
        raise ProjectError("three-phase producer artifacts changed before drawing")
    for binding in three_phase_rule_bindings(ctx.plan["tasks"]):
        if binding["consumer"] == task["id"] and changed(ctx.pins.three_phase_rule[binding["check"]]):
            raise ProjectError("three-phase rule artifacts changed before drawing")
    from ..three_phase_drawing import run as draw_three_phase

    producer = ctx.producer(parent)
    project, study_folder = three_phase_locations(ctx.root, ctx.out, producer)
    payload = draw_three_phase(project, study_folder, folder, ctx.host.graphviz, ctx.host.autocad)
    if (
        payload.get("dxf_identity_pass") is not True
        or payload.get("native", {}).get("native_reopen_pass") is not True
        or payload["native"]["plot"].get("pdf_reference_pass") is not True
    ):
        raise ProjectError("three-phase native/plot verification did not pass")
    return Outcome("pass", payload["scope"] + "; actual page visual/engineering review remains pending")


def three_phase_regulations(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome(
            "pending",
            "upstream three-phase study " + parent + " did not pass; regulatory binding not executed",
        )
    if changed(ctx.pins.three_phase[parent]):
        raise ProjectError("three-phase producer artifacts changed before rules")
    from ..three_phase_regulations import run as phase_rules

    producer = ctx.producer(parent)
    project, study_folder = three_phase_locations(ctx.root, ctx.out, producer)
    payload = phase_rules(
        project,
        study_folder,
        ctx.local(task["basis"]),
        ctx.local(task["pack"]),
        ctx.root / task["sources"],
        folder,
    )
    status = payload["status"]
    reason = payload["scope"]
    ctx.pins.three_phase_rule[task["id"]] = file_hashes(folder)
    return Outcome(status, reason)


HANDLERS = {
    "three_phase": three_phase,
    "three_phase_ifc_project": three_phase_ifc_project,
    "three_phase_ifc": three_phase_binding,
    "three_phase_topology": three_phase_binding,
    "three_phase_bend_limits": three_phase_binding,
    "three_phase_coordination": three_phase_binding,
    "three_phase_cable_regulations": three_phase_binding,
    "cable_route_drawing": cable_route_drawing,
    "three_phase_drawing": three_phase_drawing,
    "three_phase_regulations": three_phase_regulations,
}
