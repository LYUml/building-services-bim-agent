"""Drainage, demand and plumbing pump calculations."""

from ..engine import ProjectError
from ..source_refs import file_hash as digest
from ..workflow_artifacts import IFC_ARTIFACTS
from ..workflow_sources import read_json
from .context import Execution, Outcome


def drainage_connections(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..drainage_connections import run

    payload = run(ctx.local(task["project"]), folder / "connections.json")
    status = payload["status"]
    reason = payload["scope"]
    ctx.pins.drainage_connection[task["id"]] = digest(folder / "connections.json")
    return Outcome(status, reason)


def drainage_stack_demand(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..drainage_stack_demand import run

    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome(
            "pending", "upstream connection review " + parent + " did not pass; stack demand not executed"
        )
    original = ctx.producer(parent)
    artifact = ctx.out / parent / "connections.json"
    if digest(artifact) != ctx.pins.drainage_connection[parent]:
        raise ProjectError("Connection producer artifact changed")
    payload = run(ctx.local(original["project"]), ctx.local(task["basis"]), folder)
    if digest(artifact) != ctx.pins.drainage_connection[parent] or read_json(artifact) != read_json(
        folder / "connections.json"
    ):
        raise ProjectError("Fresh connection review differs from inherited producer")
    return Outcome(
        {"calculated": "pass", "pending": "pending", "fail": "fail"}[payload["status"]], payload["scope"]
    )


def demand(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from .. import discharge_demand_study, plumbing_demand_study

    adapter = plumbing_demand_study if task["kind"] == "plumbing_demand" else discharge_demand_study
    payload = adapter.run(ctx.local(task["project"]), folder / "demand.json")
    return Outcome(
        {"calculated": "pass", "pending": "pending", "inapplicable": "fail"}[payload["status"]],
        payload["scope"] + "; mathematical task only, full engineering acceptance pending",
    )


def drainage_input(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..drainage_input import run

    payload = run(ctx.local(task["project"]), folder)
    return Outcome(
        "pass", payload["scope"] + "; model preparation only, native parse and simulation unverified"
    )


def plumbing_pump_set(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..plumbing_pump_set import run

    payload = run(
        *(ctx.local(task[key]) for key in ("project", "basis", "pack")), ctx.root / task["sources"], folder
    )
    return Outcome(payload["status"], payload["scope"])


def plumbing_pump_regulations(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task.get("depends_on")
    if parent and ctx.tasks[parent]["status"] != "pass":
        return Outcome("pending", "upstream saved network did not pass; plumbing capacity not executed")
    if parent:
        from ..ifc_plumbing_pump import run

        producer = ctx.producer(parent)
        saved_ifc = None
        if producer["kind"] == "ifc_network":
            inherited = producer.get("depends_on")
            saved_ifc = (
                ctx.out / inherited / IFC_ARTIFACTS[ctx.tasks[inherited]["kind"]]
                if inherited
                else ctx.local(producer["ifc"])
            )
        payload = run(
            ctx.out / parent,
            *(ctx.local(producer[key]) for key in ("project", "model", "binding")),
            *(ctx.local(task[key]) for key in ("curve", "basis", "pack")),
            ctx.root / task["sources"],
            folder,
            saved_ifc=saved_ifc,
        )
    else:
        from ..plumbing_pump_binding import run

        payload = run(
            *(ctx.local(task[key]) for key in ("project", "curve", "basis", "pack")),
            ctx.root / task["sources"],
            folder,
        )
    return Outcome(
        payload["status"],
        "fresh single-line pump capacity with sourced tank association and WSD checks; duplication, controls and full acceptance pending",
    )


def epanet_pipe_regulations(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..epanet_pipe_regulations import run

    payload = run(
        ctx.local(task["project"]),
        ctx.local(task["basis"]),
        ctx.local(task["pack"]),
        (ctx.root / task["sources"]).resolve(),
        folder,
    )
    return Outcome(
        payload["status"],
        "fresh EPANET speed and distributed friction bound to scoped rules; fluid applicability and full conformity pending",
    )


HANDLERS = {
    "drainage_connections": drainage_connections,
    "drainage_stack_demand": drainage_stack_demand,
    "plumbing_demand": demand,
    "discharge_demand": demand,
    "drainage_input": drainage_input,
    "plumbing_pump_set": plumbing_pump_set,
    "plumbing_pump_regulations": plumbing_pump_regulations,
    "epanet_pipe_regulations": epanet_pipe_regulations,
}
