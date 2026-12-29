"""Drawing intake, document production and native CAD handoff."""

import json

from ..engine import ProjectError
from .context import Execution, Outcome


def base_overlay(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    drawing = ctx.local(task["drawing"])
    if (drawing.suffix.lower() == ".dwg" or task.get("sheet")) and (not ctx.host.autocad):
        return Outcome("pending", "AutoCAD required for source DWG or requested fixed-scale sheet")
    from ..cad_overlay import run

    run(
        ctx.local(task["project"]),
        drawing,
        ctx.local(task["selection"]),
        ctx.local(task["settings"]),
        folder,
        ctx.host.autocad,
        ctx.local(task["sheet"]) if task.get("sheet") else None,
    )
    return Outcome(
        "pass",
        "supported base entities preserved and electrical devices placed; native/physical PDF checks recorded when requested; full design and visual acceptance pending",
    )


def drawing_document(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    if not ctx.host.autocad:
        return Outcome(
            "pending",
            "AutoCAD executable not supplied for general drawing authoring; no native drawing produced",
        )
    from ..drawing_access import needs_graphviz

    if needs_graphviz(ctx.local(task["project"])) and not ctx.host.graphviz:
        return Outcome(
            "pending", "Graphviz executable not supplied for graph drawing; no native drawing produced"
        )
    from ..drawing_access import inspect as inspect_drawing
    from ..drawing_access import run as draw

    project = ctx.local(task["project"])
    payload = draw(project, folder, autocad=ctx.host.autocad, graphviz=ctx.host.graphviz)
    checked = inspect_drawing(project, folder)
    if checked != payload or not checked.get("integrity_pass") or (not checked.get("native_reopen_pass")):
        raise ProjectError("General drawing native correspondence is incomplete")
    return Outcome(
        "pass",
        "Declared editable document saved/reopened and actual PDF scale checked; source interpretation, visual and engineering acceptance remain pending",
    )


def drawing_intake(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    drawing = ctx.local(task["drawing"])
    if drawing.suffix.lower() == ".dwg" and (not ctx.host.autocad):
        return Outcome("pending", "AutoCAD executable not supplied for source DWG extraction")
    from ..cad_intake import run

    selected = ctx.local(task["selection"]) if task.get("selection") else None
    run(drawing, folder, selected, ctx.host.autocad)
    return Outcome(
        "pass",
        "read-only drawing inventory and explicitly selected unit-checked geometry; semantic, DWG fidelity and visual acceptance pending",
    )


def concept_section(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome("pending", "upstream native facade did not pass; section drawing not executed")
    if not ctx.host.autocad:
        return Outcome("pending", "AutoCAD executable not supplied; native section drawing not executed")
    from ..concept_section import run as sections

    facade_task = ctx.producer(parent)
    producer = ctx.producer(facade_task["depends_on"])
    payload = sections(
        ctx.out / parent / "facade.ifc",
        ctx.local(producer["project"]),
        ctx.local(producer["concept_layout"]),
        ctx.local(facade_task["basis"]),
        ctx.local(task["basis"]),
        folder,
        ctx.host.autocad,
    )
    return Outcome(
        "pass" if payload["native_reopen_pass"] else "fail",
        "Saved native facade sections, independent saved/native-export audit and reopened DWG/fixed-scale PDF only; actual plot review and full architectural/MEP acceptance remain separate",
    )


def native_cad(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    upstream = ctx.tasks[task["depends_on"]]
    if upstream["status"] != "pass":
        return Outcome(
            "pending",
            f"upstream electrical producer {task['depends_on']} is {upstream['status']}; native conversion waits for passing source evidence",
        )
    if ctx.host.autocad:
        from ..native_cad import convert, plot

        base = ctx.out / task["depends_on"]
        if upstream["kind"] == "electrical_coordination":
            base = base / "electrical"
        if upstream["kind"] == "electrical_lighting":
            base = base / "shared" / "electrical"
        dxf = base / "devices.dxf"
        payload = convert(dxf, folder, ctx.host.autocad)
        payload["plot"] = plot(folder / "devices.dwg", dxf, folder / "devices.pdf", ctx.host.autocad)
        (folder / "native-verification.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return Outcome("pass", "native reopen/geometry checks and PDF generation; visual acceptance pending")
    return Outcome("pending", "AutoCAD executable not supplied")


HANDLERS = {
    "base_overlay": base_overlay,
    "drawing_document": drawing_document,
    "drawing_intake": drawing_intake,
    "concept_section": concept_section,
    "native_cad": native_cad,
}
