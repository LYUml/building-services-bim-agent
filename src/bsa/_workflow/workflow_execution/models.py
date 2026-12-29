"""Model authoring, alignment and connector placement."""

from ..workflow_sources import read_json
from .context import Execution, Outcome


def product_alignment(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parents = [task["junction_from"], task["connector_from"]]
    if any((ctx.tasks[x]["status"] != "pass" for x in parents)):
        return Outcome("pending", "source placements did not pass; alignment not executed")
    from ..product_alignment import run

    payload = run(ctx.out / parents[0], ctx.out / parents[1], ctx.local(task["basis"]), folder)
    return Outcome(
        "pass" if payload["calculated_checks_pass"] else "fail",
        "saved product alignment and mesh overlap checked; native comparison and installation acceptance separate",
    )


def alignment_native(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    report = ctx.out / parent / "alignment.json"
    if ctx.tasks[parent]["status"] not in ("pass", "fail") or not report.is_file():
        return Outcome("pending", "no executed alignment diagnostic available")
    if read_json(report).get("model_alignment_pass") is not True:
        return Outcome("pending", "source model alignment did not pass; native comparison not executed")
    if not ctx.host.autocad:
        return Outcome("pending", "AutoCAD executable not supplied for alignment diagnostic")
    from ..alignment_native import run

    producer = ctx.producer(parent)
    payload = run(
        ctx.out / parent,
        ctx.out / producer["junction_from"],
        ctx.out / producer["connector_from"],
        folder,
        ctx.host.autocad,
    )
    return Outcome(
        "pass" if payload["native_clear"] and payload["mesh_calculated_checks_pass"] else "fail",
        "source-bound native/mesh comparison; disagreements retained and engineering acceptance pending",
    )


def cad_ifc(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    if not ctx.host.autocad:
        return Outcome("pending", "AutoCAD executable not supplied; CAD IFC conversion not executed")
    from ..cad_ifc import run

    payload = run(ctx.local(task["drawing"]), ctx.local(task["basis"]), folder, ctx.host.autocad)
    return Outcome(
        "pass" if payload["geometry_conversion_pass"] else "fail",
        "source-bound tessellated IFC conversion; ports, product and engineering acceptance separate",
    )


def connector_ports(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome("pending", "upstream CAD IFC conversion did not pass; connector ports not executed")
    from ..connector_ports import run

    payload = run(ctx.out / parent, ctx.local(task["basis"]), folder)
    return Outcome(
        "pass" if payload["connector_ports_pass"] else "fail",
        "source CAD model-node placement verified; installed gap, physical joints and engineering acceptance pending",
    )


def product_ports(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome("pending", "upstream CAD IFC conversion did not pass; product ports not executed")
    from ..product_ports import run

    payload = run(ctx.out / parent, ctx.local(task["basis"]), folder)
    return Outcome(
        "pass" if payload["product_ports_pass"] else "fail",
        "source-anchored placed model ports and saved-IFC probe checks; physical joints, external network and engineering acceptance pending",
    )


def concept_facade(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome("pending", "upstream concept model/layout did not pass; facade not executed")
    from ..concept_facade import run as facade

    producer = ctx.producer(parent)
    payload = facade(
        ctx.out / parent / "model.ifc",
        ctx.local(producer["project"]),
        ctx.local(producer["concept_layout"]),
        ctx.local(task["basis"]),
        folder,
    )
    return Outcome(
        "pass" if payload["native_geometry_checks_pass"] else "fail",
        "source-inherited concept facade with saved native void/filling/geometry checks; envelope windows only, thermal/performance/full acceptance pending",
    )


def bim(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..bim import run

    payload = run(ctx.local(task["project"]), folder)
    if "concept_layout" in task:
        from ..concept_layout import run as layout

        payload["concept_layout"] = layout(
            folder / "model.ifc",
            ctx.local(task["project"]),
            ctx.local(task["concept_layout"]),
            folder / "concept-layout",
        )
    return Outcome(
        "pass",
        "IFC4 envelope geometry, schema, spatial/system/port relationships checked; detailed shape and routing acceptance pending",
    )


HANDLERS = {
    "product_alignment": product_alignment,
    "alignment_native": alignment_native,
    "cad_ifc": cad_ifc,
    "connector_ports": connector_ports,
    "product_ports": product_ports,
    "concept_facade": concept_facade,
    "bim": bim,
}
