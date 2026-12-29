"""Drawing production and native conversion from IFC artifacts."""

from pathlib import Path

from ..engine import ProjectError
from ..source_refs import file_hash as digest
from ..workflow_artifacts import IFC_ARTIFACTS, ROUTE_MODEL_ARTIFACTS
from .context import Execution, Outcome


def ifc_views_native(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    dependency = task.get("depends_on")
    if dependency and ctx.tasks[dependency]["status"] != "pass":
        return Outcome("pending", "upstream IFC multiview producer did not pass; no native sheets fabricated")
    if not ctx.host.autocad:
        return Outcome("pending", "AutoCAD executable not supplied for native IFC multiview set")
    from ..ifc_views import run_native

    manifest = ctx.out / dependency / "views.json" if dependency else ctx.local(task["manifest"])
    payload = run_native(manifest, folder, ctx.host.autocad)
    return Outcome(
        "pass" if payload["calculated_checks_pass"] else "fail",
        "per-view DWG reopen/GUID audits and fixed-scale PDF references; merged pages retained; actual visual and installation acceptance pending",
    )


def ifc_views(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    dependency = task.get("depends_on")
    if dependency and ctx.tasks[dependency]["status"] != "pass":
        return Outcome("pending", "upstream IFC producer did not pass; no multiview drawing fabricated")
    from ..ifc_views import run

    if dependency and ctx.tasks[dependency]["kind"] == "module_authoring":
        from ..workflow_modules import authored_model

        producer = ctx.producer(dependency)
        source, _ = authored_model(ctx.out, producer)
    else:
        source = (
            ctx.out / dependency / IFC_ARTIFACTS[ctx.tasks[dependency]["kind"]]
            if dependency
            else ctx.local(task["ifc"])
        )
    payload = run(source, ctx.local(task["settings"]), folder)
    return Outcome(
        "pass" if payload["calculated_checks_pass"] else "fail",
        "complete per-view segment/end-on symbols and combined axis coverage; true/projected lengths and GUIDs retained; native/physical/visual acceptance separate",
    )


def ifc_equipment(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    dependency = task.get("depends_on")
    if dependency and ctx.tasks[dependency]["status"] != "pass":
        return Outcome("pending", "upstream HVAC analysis did not pass; no equipment drawing fabricated")
    from ..ifc_equipment import run

    source = (
        ctx.out / dependency / IFC_ARTIFACTS[ctx.tasks[dependency]["kind"]]
        if dependency
        else ctx.local(task["ifc"])
    )
    report = ctx.out / dependency / "thermal-binding.json" if dependency else ctx.local(task["report"])
    payload = run(source, report, ctx.local(task["settings"]), folder)
    return Outcome(
        "pass" if payload["calculated_checks_pass"] else "fail",
        "saved HVAC identity/box geometry/results to plan and equipment schedule; native and installation acceptance separate",
    )


def ifc_native(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    dependency = task.get("depends_on")
    if dependency and ctx.tasks[dependency]["status"] != "pass":
        return Outcome("pending", "upstream IFC drawing did not pass; no native drawing fabricated")
    if not ctx.host.autocad:
        return Outcome("pending", "AutoCAD executable not supplied for native IFC diagram")
    from ..ifc_native import run

    source = (
        ctx.out
        / dependency
        / ("equipment.dxf" if ctx.tasks[dependency]["kind"] == "ifc_equipment" else "segments.dxf")
        if dependency
        else ctx.local(task["dxf"])
    )
    engine = Path(ctx.host.autocad).resolve()
    if engine.is_file():
        ctx.runtime_inputs[str(engine)] = digest(engine)
    payload = run(source, ctx.local(task["settings"]), folder, ctx.host.autocad)
    if digest(engine) != ctx.runtime_inputs[str(engine)]:
        raise ProjectError("AutoCAD executable changed during native IFC delivery")
    return Outcome(
        "pass" if payload["native_reopen_pass"] and payload["plot"]["pdf_reference_pass"] else "fail",
        "isolated native DWG reopen, geometry/IFC XDATA reconciliation and physical PDF reference verified; visual/installation acceptance pending",
    )


def ifc_route_drawing(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    dependency = task.get("depends_on")
    if dependency and ctx.tasks[dependency]["status"] != "pass":
        return Outcome("pending", "upstream IFC producer did not pass; no route drawing fabricated")
    from ..ifc_route_drawing import run

    source = (
        ctx.out / dependency / IFC_ARTIFACTS[ctx.tasks[dependency]["kind"]]
        if dependency
        else ctx.local(task["ifc"])
    )
    source_model = (
        ctx.local(task["model"])
        if "model" in task
        else ctx.out / dependency / ROUTE_MODEL_ARTIFACTS[ctx.tasks[dependency]["kind"]]
    )
    payload = run(source, source_model, ctx.local(task["settings"]), folder)
    return Outcome(
        "pass" if payload["calculated_checks_pass"] else "fail",
        "source-checked saved circular walls and finite arcs to GUID-linked planar axes/OD outlines; product and installation acceptance pending",
    )


def ifc_drawing(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    dependency = task.get("depends_on")
    if dependency and ctx.tasks[dependency]["status"] != "pass":
        return Outcome("pending", "upstream IFC producer did not pass; no drawing fabricated")
    from ..ifc_drawing import run

    source = (
        ctx.out / dependency / IFC_ARTIFACTS[ctx.tasks[dependency]["kind"]]
        if dependency
        else ctx.local(task["ifc"])
    )
    payload = run(source, ctx.local(task["settings"]), folder)
    return Outcome(
        "pass" if payload["calculated_checks_pass"] else "fail",
        "saved hollow profiles and ports reconciled to schedule/projected centreline DXF; native and installation drawing acceptance pending",
    )


HANDLERS = {
    "ifc_views_native": ifc_views_native,
    "ifc_views": ifc_views,
    "ifc_equipment": ifc_equipment,
    "ifc_native": ifc_native,
    "ifc_route_drawing": ifc_route_drawing,
    "ifc_drawing": ifc_drawing,
}
