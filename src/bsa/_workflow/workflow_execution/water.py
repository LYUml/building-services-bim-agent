"""Water coordination, circulation studies and pump selection."""

import json

from ..engine import ProjectError
from ..workflow_artifacts import IFC_ARTIFACTS, NETWORK_ARTIFACTS, screening_project
from .context import Execution, Outcome


def pump_operating_point(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    dependency = task.get("depends_on")
    if dependency and ctx.tasks[dependency]["status"] != "pass":
        return Outcome(
            "pending", "upstream network producer did not pass; no pump operating point fabricated"
        )
    from ..pump import run

    network_source = (
        ctx.out / dependency / NETWORK_ARTIFACTS[ctx.tasks[dependency]["kind"]]
        if dependency
        else ctx.local(task["project"])
    )
    payload = run(network_source, ctx.local(task["curve"]), folder)
    return Outcome(
        "pass" if payload["calculated_checks_pass"] else "fail",
        "source-bounded single-terminal pump/system intersection and selected pressure rerun; efficiency, motor, NPSH and full engineering acceptance pending",
    )


def water_coordination(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    dependency = task.get("depends_on")
    if dependency and ctx.tasks[dependency]["status"] != "pass":
        return Outcome(
            "pending", "upstream IFC producer did not pass; no water geometry or result fabricated"
        )
    from ..water_binding import run

    source = (
        ctx.out / dependency / IFC_ARTIFACTS[ctx.tasks[dependency]["kind"]]
        if dependency
        else ctx.local(task["ifc"])
    )
    payload = run(ctx.local(task["project"]), source, ctx.local(task["binding"]), folder)
    return Outcome(
        "pass" if payload["calculated_checks_pass"] else "fail",
        "saved IFC GUID/profile/connected reversible routes bound to EPANET; source copy unchanged; physical fittings, product/visual/domain acceptance pending",
    )


def regulated_water_model(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..regulated_water_model import run

    files = [
        ctx.local(task[key])
        for key in (
            "project",
            "model",
            "binding",
            "catalogue",
            "geometry",
            "basis",
            "classifications",
            "pack",
        )
    ]
    payload = run(*files, ctx.root / task["sources"], folder)
    return Outcome("pass" if payload["calculated_checks_pass"] else "fail", payload["scope"])


def circulation_pump_design(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..circulation_pump_design import run

    parent = task.get("depends_on")
    recovery = None
    may_iterate = (
        parent and ctx.tasks[parent]["status"] == "fail" and (task.get("allow_failed_baseline") is True)
    )
    if parent and ctx.tasks[parent]["status"] != "pass" and (not may_iterate):
        return Outcome("pending", "upstream water model unavailable; screening not executed")
    if may_iterate:
        from ..iteration_baseline import verify_failed_baseline

        baseline = ctx.producer(parent)
        recovery = verify_failed_baseline(
            ctx.out / parent, ctx.local(baseline["project"]), ctx.local(baseline["binding"])
        )
    source = screening_project(task, ctx.plan["tasks"], ctx.root, ctx.out)
    payload = run(
        source,
        *(ctx.local(task[key]) for key in ("catalogue", "thermal_basis", "rule_basis", "pack")),
        ctx.root / task["sources"],
        folder,
    )
    screening_project(task, ctx.plan["tasks"], ctx.root, ctx.out)
    if recovery is not None:
        if (
            verify_failed_baseline(
                ctx.out / parent, ctx.local(baseline["project"]), ctx.local(baseline["binding"])
            )
            != recovery
        ):
            raise ProjectError("iteration baseline changed")
        payload["baseline_recovery"] = recovery
        (folder / "pump-screening.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return Outcome(
        "pass" if payload["feasible_candidate_found"] and payload["selected_rerun_pass"] else "fail",
        "bounded sourced pump screening with hydraulic/thermal/pipe-rule checks and selected rerun; product/full acceptance pending",
    )


def selected_pump_ifc(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome(
            "pending", "upstream pump screening has no passing selection; IFC revision not executed"
        )
    from ..selected_pump_ifc import run

    screen = ctx.producer(parent)
    bound = ctx.producer(screen["depends_on"])
    payload = run(
        ctx.out / bound["id"],
        ctx.out / parent,
        ctx.local(bound["project"]),
        ctx.local(bound["binding"]),
        ctx.local(screen["catalogue"]),
        folder,
    )
    return Outcome(
        "pass" if payload["calculated_checks_pass"] else "fail",
        "selected curve on new IFC with stable pump/port identity and fresh hydraulic rebind; product geometry and full acceptance pending",
    )


def ifc_circulation_checks(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome(
            "pending", "upstream saved water coordination did not pass; combined checks not executed"
        )
    from ..ifc_circulation_checks import run

    producer = ctx.producer(parent)
    if producer["kind"] == "selected_pump_ifc":
        screen = ctx.producer(producer["depends_on"])
        bound = ctx.producer(screen["depends_on"])
        directory = ctx.out / parent / "rebound"
        template = ctx.out / parent / "selected-template.json"
        binding = ctx.local(bound["binding"])
    else:
        directory = ctx.out / parent
        template = ctx.local(producer["project"])
        binding = ctx.local(producer["binding"])
    payload = run(
        directory,
        template,
        binding,
        ctx.local(task["thermal_basis"]),
        ctx.local(task["rule_basis"]),
        ctx.local(task["pack"]),
        ctx.root / task["sources"],
        folder,
    )
    return Outcome(
        payload["status"],
        "saved IFC-derived circulation thermal and scoped pipe rules; full acceptance pending",
    )


def circulation_duty(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..circulation_duty import run

    payload = run(ctx.local(task["project"]), ctx.local(task["basis"]), folder)
    return Outcome(
        "pass" if payload["calculated_checks_pass"] else "fail",
        "fresh circulation flow and sourced thermal transport targets; heat transfer, load coverage and full acceptance pending",
    )


def water_network(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..epanet import run

    parent = task.get("depends_on")
    if parent and ctx.tasks[parent]["status"] != "pass":
        return Outcome(
            "pending", "upstream pump screening has no passing selection; native water run not executed"
        )
    if parent:
        from ..circulation_pump_design import selected_input

        producer = ctx.producer(parent)
        source = selected_input(
            ctx.out / parent,
            screening_project(producer, ctx.plan["tasks"], ctx.root, ctx.out),
            ctx.local(producer["catalogue"]),
        )
    else:
        source = ctx.local(task["project"])
    payload = run(source, folder)
    return Outcome(
        "pass" if payload["calculated_checks_pass"] else "fail",
        "steady EPANET water graph, static head, sourced numerical/target checks; route binding, power and full acceptance pending",
    )


HANDLERS = {
    "pump_operating_point": pump_operating_point,
    "water_coordination": water_coordination,
    "regulated_water_model": regulated_water_model,
    "circulation_pump_design": circulation_pump_design,
    "selected_pump_ifc": selected_pump_ifc,
    "ifc_circulation_checks": ifc_circulation_checks,
    "circulation_duty": circulation_duty,
    "water_network": water_network,
}
