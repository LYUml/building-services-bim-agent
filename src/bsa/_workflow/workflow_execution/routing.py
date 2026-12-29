"""Route search, pressure, materials, joins and ports."""

from ..workflow_artifacts import IFC_ARTIFACTS
from .context import Execution, Outcome


def route_pressure(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    dependency = task["depends_on"]
    if ctx.tasks[dependency]["status"] != "pass":
        return Outcome("pending", "upstream material QA did not pass; extended pressure not executed")
    from ..route_pressure import run

    payload = run(ctx.out / dependency, ctx.local(task["basis"]), folder)
    return Outcome("pass" if payload["calculated_checks_pass"] else "fail", payload["scope"])


def route_material(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    dependency = task["depends_on"]
    if ctx.tasks[dependency]["status"] != "pass":
        return Outcome("pending", "upstream joined route did not pass; material QA not executed")
    from ..route_material import run

    payload = run(ctx.out / dependency, ctx.local(task["basis"]), folder)
    return Outcome("pass" if payload["calculated_checks_pass"] else "fail", payload["scope"])


def route_join(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    dependency = task["depends_on"]
    if ctx.tasks[dependency]["status"] != "pass":
        return Outcome("pending", "upstream source-port route did not pass; no joined model fabricated")
    from ..route_join import run

    payload = run(ctx.out / dependency, folder)
    return Outcome("pass" if payload["calculated_checks_pass"] else "fail", payload["scope"])


def route_ports(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    dependency = task.get("depends_on")
    if dependency and ctx.tasks[dependency]["status"] != "pass":
        return Outcome("pending", "upstream native IFC did not pass; no endpoint or route fabricated")
    from ..route_ports import run

    source = (
        ctx.out / dependency / IFC_ARTIFACTS[ctx.tasks[dependency]["kind"]]
        if dependency
        else ctx.local(task["ifc"])
    )
    payload = run(
        source, *(ctx.local(task[key]) for key in ("basis", "routing", "settings", "network")), folder
    )
    return Outcome("pass" if payload["calculated_checks_pass"] else "fail", payload["scope"])


def route(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    if task["kind"] == "route_model":
        from ..route_model import run
    else:
        from ..route_optimize import run
    payload = run(*(ctx.local(task[key]) for key in ("routing", "settings", "network")), folder)
    return Outcome(
        "pass" if payload["calculated_checks_pass"] else "fail",
        "searched finite-radius pipe route, actual saved IFC and prescribed-flow pressure checks; obstacle correspondence, self-clash and complete engineering acceptance remain separate",
    )


HANDLERS = {
    "route_pressure": route_pressure,
    "route_material": route_material,
    "route_join": route_join,
    "route_ports": route_ports,
    "route_model": route,
    "route_optimize": route,
}
