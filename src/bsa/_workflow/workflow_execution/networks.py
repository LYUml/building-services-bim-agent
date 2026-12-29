"""Network sizing, coordination and rectangular duct analysis."""

import json

from ..engine import ProjectError
from ..workflow_artifacts import IFC_ARTIFACTS
from .context import Execution, Outcome, changed, file_hashes


def network_model_design(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..network_model_design import run

    files = [ctx.local(task[key]) for key in ("project", "model", "binding", "catalogue", "geometry")]
    payload = run(*files, folder)
    return Outcome(
        "pass" if payload["calculated_checks_pass"] else "fail",
        "source-backed envelopes/explicit walls resized on fixed endpoints; saved IFC dimensions and derived pressure reconciled; actual products/clashes/full acceptance pending",
    )


def network_design(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..network_design import run

    payload = run(ctx.local(task["project"]), ctx.local(task["catalogue"]), folder)
    return Outcome(
        "pass" if payload["feasible_design_found"] and payload["selected_rerun_pass"] else "fail",
        "exhaustive supplied-catalogue circular tree sizing; failed candidates retained; optimum conditional on fixed route/K/demand and full design acceptance pending",
    )


def network_coordination(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..network_binding import run

    payload = run(ctx.local(task["project"]), ctx.local(task["model"]), ctx.local(task["binding"]), folder)
    return Outcome(
        "pass" if payload["calculated_checks_pass"] else "fail",
        "IFC port-derived circular route dimensions and prescribed-flow pressure budget; detailed routing and full acceptance pending",
    )


def rectangular_drawing(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome("pending", "upstream rectangular model did not pass; drawing not executed")
    if not ctx.host.autocad:
        return Outcome("pending", "AutoCAD executable not supplied; rectangular drawing not executed")
    from ..ifc_native import run as native
    from ..rectangular_drawing import run as draw

    producer = ctx.producer(parent)
    source = ctx.out / parent / IFC_ARTIFACTS[producer["kind"]]
    model = (
        ctx.out / parent / "selected-model.json"
        if producer["kind"] == "rectangular_model_design"
        else ctx.local(producer["model"])
    )
    payload = draw(source, model, ctx.local(task["settings"]), folder)
    native(folder / "segments.dxf", ctx.local(task["sheet"]), folder / "native", ctx.host.autocad)
    from ..rectangular_drawing_audit import audit

    export_audit = audit(
        folder / "native/native-reopen/source-export.dxf",
        payload["elements"],
        payload["axes"],
        payload["annotation_height_m"],
    )
    (folder / "native-source-audit.json").write_text(json.dumps(export_audit, indent=2), encoding="utf-8")
    if changed(ctx.pins.rectangular[parent]):
        raise ProjectError("rectangular model changed during native drawing")
    return Outcome(
        "pass",
        payload["scope"] + "; native DWG/scale verified, actual visual and full engineering review separate",
    )


def rectangular_model_design(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..rectangular_model_design import run

    payload = run(
        *(ctx.local(task[key]) for key in ("project", "model", "binding", "catalogue", "geometry")), folder
    )
    status = (
        "pass"
        if payload["calculated_checks_pass"]
        and payload["stable_object_port_ids_match"]
        and payload["fixed_endpoints_pass"]
        else "fail"
    )
    reason = payload["scope"]
    ctx.pins.rectangular[task["id"]] = file_hashes(folder)
    return Outcome(status, reason)


def rectangular_network_binding(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..rectangular_binding import run

    payload = run(*(ctx.local(task[key]) for key in ("project", "model", "binding")), folder)
    status = "pass" if payload["saved_ifc_geometry_match"] and payload["calculated_checks_pass"] else "fail"
    reason = payload["scope"]
    ctx.pins.rectangular[task["id"]] = file_hashes(folder)
    return Outcome(status, reason)


def rectangular_network_design(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..rectangular_design import run

    payload = run(ctx.local(task["project"]), ctx.local(task["catalogue"]), folder)
    status = "pass" if payload["feasible_design_found"] and payload["selected_rerun_pass"] else "fail"
    reason = payload["scope"]
    ctx.pins.rectangular[task["id"]] = file_hashes(folder)
    return Outcome(status, reason)


def rectangular_network(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task.get("depends_on")
    if parent and ctx.tasks[parent]["status"] != "pass":
        return Outcome("pending", "upstream rectangular selection did not pass; analysis not executed")
    from ..rectangular_network import run

    if parent:
        if changed(ctx.pins.rectangular[parent]):
            raise ProjectError("rectangular producer artifacts changed before analysis")
        from ..rectangular_design import selected_input

        producer = ctx.producer(parent)
        source = selected_input(
            ctx.out / parent, ctx.local(producer["project"]), ctx.local(producer["catalogue"])
        )
    else:
        source = ctx.local(task["project"])
    payload = run(source, folder)
    return Outcome(
        "pass" if payload["calculated_checks_pass"] else "fail",
        payload["scope"] + "; geometry, product and Hong Kong acceptance pending",
    )


def network(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..network import run

    payload = run(ctx.local(task["project"]), folder)
    return Outcome(
        "pass" if payload["calculated_checks_pass"] else "fail",
        "prescribed-demand circular tree flow/pressure budget only; operating point, physical routing and domain acceptance pending",
    )


HANDLERS = {
    "network_model_design": network_model_design,
    "network_design": network_design,
    "network_coordination": network_coordination,
    "rectangular_drawing": rectangular_drawing,
    "rectangular_model_design": rectangular_model_design,
    "rectangular_network_binding": rectangular_network_binding,
    "rectangular_network_design": rectangular_network_design,
    "rectangular_network": rectangular_network,
    "network": network,
}
