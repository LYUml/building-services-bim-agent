"""Air allocation, duct schedules, sheets and terminal throw."""

from ..source_refs import file_hash as digest
from .context import Execution, Outcome


def air_allocation(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    if task["id"] in ctx.module_selection["providers"]:
        from ..module_air_allocation import run as allocation_module

        payload = allocation_module(
            ctx.local(task["project"]),
            folder,
            disabled=ctx.module_selection["providers"][task["id"]]
            in ctx.module_selection["disabled_providers"],
        )
        ctx.outputs.module.append(folder / "module/result.json")
        status = {"completed": "pass", "failed": "fail", "unavailable": "pending", "pending": "pending"}[
            payload["execution"]["status"]
        ]
        reason = payload["acceptance"]["scope"]
    else:
        from ..air_allocation import run

        payload = run(ctx.local(task["project"]), folder)
        status = "pass"
        reason = payload["scope"]
    if status == "pass":
        ctx.pins.allocation[task["id"]] = digest(folder / "allocation.json")
    return Outcome(status, reason)


def duct_schedule(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..duct_schedule import run

    parent = task.get("depends_on")
    if parent and ctx.tasks[parent]["status"] != "pass":
        return Outcome(
            "pending", "upstream allocation " + parent + " did not pass; duct schedule not executed"
        )
    inherited = (
        {}
        if not parent
        else dict(
            allocation_path=ctx.out / parent / "allocation.json",
            allocation_sha256=ctx.pins.allocation[parent],
        )
    )
    payload = run(ctx.local(task["project"]), folder, **inherited)
    status = payload["status"]
    reason = payload["scope"]
    ctx.pins.duct_schedule[task["id"]] = digest(folder / "results.json")
    return Outcome(status, reason)


def duct_sheet(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..duct_sheet import run

    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome(
            "pending", "upstream duct schedule " + parent + " did not pass; sheet update not executed"
        )
    if task.get("writer") == "uc4n":
        from ..duct_sheet_provider import run as run_provider

        payload = run_provider(
            ctx.source, task, ctx.out / parent / "results.json", ctx.pins.duct_schedule[parent], folder
        )
    else:
        payload = run(
            ctx.local(task["drawing"]),
            ctx.out / parent / "results.json",
            ctx.local(task["binding"]),
            folder,
            inherited_schedule_sha256=ctx.pins.duct_schedule[parent],
        )
    status = "pass"
    reason = (
        payload["scope"] + "; DXF preparation only, native reopening and actual plot review remain pending"
    )
    ctx.pins.duct_sheet[task["id"]] = digest(folder / "Supply Air Distribution.dxf")
    return Outcome(status, reason)


def duct_sheet_native(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..duct_sheet_native import run

    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome(
            "pending", "upstream duct sheet " + parent + " did not pass; native adapter not executed"
        )
    if not ctx.host.autocad:
        return Outcome("pending", "AutoCAD runtime not supplied; native adapter not executed")
    payload = run(
        ctx.out / parent / "Supply Air Distribution.dxf",
        ctx.local(task["settings"]),
        folder,
        ctx.host.autocad,
        inherited_source_sha256=ctx.pins.duct_sheet[parent],
    )
    return Outcome(
        "pass", payload["scope"] + "; actual plot visual and complete engineering acceptance remain pending"
    )


def terminal_throw(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..terminal_throw import run

    parent = task.get("depends_on")
    if parent and ctx.tasks[parent]["status"] != "pass":
        return Outcome(
            "pending", "upstream allocation " + parent + " did not pass; terminal lookup not executed"
        )
    inherited = (
        {}
        if not parent
        else dict(
            allocation_path=ctx.out / parent / "allocation.json",
            allocation_sha256=ctx.pins.allocation[parent],
        )
    )
    payload = run(ctx.local(task["project"]), folder, **inherited)
    return Outcome(
        "fail" if payload["outside_catalogue_cases"] else "pass",
        "Bounded catalogue interpolation only; original source, characteristic lengths and ADPI acceptance require review",
    )


HANDLERS = {
    "air_allocation": air_allocation,
    "duct_schedule": duct_schedule,
    "duct_sheet": duct_sheet,
    "duct_sheet_native": duct_sheet_native,
    "terminal_throw": terminal_throw,
}
