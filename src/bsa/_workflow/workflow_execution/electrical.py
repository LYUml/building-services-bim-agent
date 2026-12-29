"""Electrical demand, fault checks and coordination."""

from ..workflow_artifacts import IFC_ARTIFACTS
from .context import Execution, Outcome


def pump_electrical(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    pump_task = task["depends_on"]
    model_task = task["ifc_from"]
    if any((ctx.tasks[id]["status"] != "pass" for id in (pump_task, model_task))):
        return Outcome(
            "pending", "upstream pump/model did not pass; no electrical operating scenario fabricated"
        )
    from ..pump_electrical import run

    source_ifc = ctx.out / model_task / IFC_ARTIFACTS[ctx.tasks[model_task]["kind"]]
    payload = run(
        ctx.local(task["project"]),
        ctx.out / pump_task / "pump.json",
        source_ifc,
        ctx.local(task["network_binding"]),
        ctx.local(task["link"]),
        folder,
    )
    return Outcome(
        "pass" if payload["calculated_checks_pass"] else "fail",
        "replayed pump estimate explicitly bound to electrical device/IFC source port; baseline hardware retained; steady scenario and property-only IFC checked; motor/fault/full acceptance pending",
    )


def electrical_fault(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..electrical_fault import run

    payload = run(ctx.local(task["project"]), ctx.local(task["faults"]), folder)
    return Outcome(
        payload["status"],
        "sourced TN loop/device/energy proof criteria; missing or uncovered guarantees pending; actual code/product/full protection acceptance pending",
    )


def electrical(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..electrical_project import run

    payload = run(ctx.local(task["project"]), folder)
    return Outcome(
        "pass" if payload["calculated_checks_pass"] else "fail",
        "conditional electrical checks only; remaining design checks are in calculations.json",
    )


def electrical_coordination(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..coordination import run

    payload = run(ctx.local(task["project"]), ctx.local(task["geometry"]), folder)
    return Outcome(
        "pass" if payload["calculated_checks_pass"] else "fail",
        "same electrical IDs/XY/power/PF/circuits reconciled across saved calculations, DXF and IFC envelopes; final design acceptance pending",
    )


def electrical_lighting(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    if ctx.host.radiance_bin:
        from ..lighting_binding import run

        payload = run(
            ctx.local(task["project"]),
            ctx.local(task["geometry"]),
            ctx.local(task["optical"]),
            folder,
            ctx.host.radiance_bin,
        )
        return Outcome(
            "pass" if payload["calculated_checks_pass"] else "fail",
            "shared electrical/CAD/IFC light positions bound to explicit IES origins and Radiance calculation; complete physical/domain acceptance pending",
        )
    return Outcome("pending", "Radiance binary directory not supplied for bound lighting")


HANDLERS = {
    "pump_electrical": pump_electrical,
    "electrical_fault": electrical_fault,
    "electrical": electrical,
    "electrical_coordination": electrical_coordination,
    "electrical_lighting": electrical_lighting,
}
