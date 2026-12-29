"""Scoped rule checks for water, ventilation, lighting and power."""

from .context import Execution, Outcome


def water_pipe_regulations(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    if task.get("depends_on"):
        parent = task["depends_on"]
        if ctx.tasks[parent]["status"] != "pass":
            return Outcome(
                "pending", "upstream coordinated network did not pass; regulatory check not executed"
            )
        from ..ifc_water_rules import run

        producer = ctx.producer(parent)
        payload = run(
            ctx.out / parent,
            ctx.local(producer["model"]),
            ctx.local(producer["binding"]),
            ctx.local(task["basis"]),
            ctx.local(task["pack"]),
            ctx.root / task["sources"],
            folder,
        )
    else:
        from ..water_pipe_regulations import run

        payload = run(
            *(ctx.local(task[key]) for key in ("project", "basis", "pack")),
            ctx.root / task["sources"],
            folder,
        )
    if payload is None:
        return Outcome("pending", "")
    return Outcome(payload["status"], payload["scope"])


def hvac_regulations(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome(
            "pending",
            "upstream energy producer " + parent + " did not pass; native regulatory checks not executed",
        )
    from ..hvac_energy_rules import run

    payload = run(
        ctx.out / parent,
        ctx.local(task["basis"]),
        ctx.local(task["pack"]),
        ctx.root / task["sources"],
        folder,
    )
    return Outcome(payload["status"], payload["scope"] + "; whole-project conformity not established")


def lighting_regulations(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..lighting_regulations import run

    payload = run(
        *(ctx.local(task[key]) for key in ("project", "geometry", "basis", "pack")),
        ctx.root / task["sources"],
        folder,
    )
    return Outcome(
        payload["status"], payload["scope"] + "; whole-project regulatory compliance not established"
    )


def electrical_regulations(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..electrical_regulations import run

    payload = run(
        *(ctx.local(task[key]) for key in ("project", "topology", "basis", "pack")),
        ctx.root / task["sources"],
        folder,
    )
    return Outcome(
        payload["status"], payload["scope"] + "; whole-project regulatory compliance not established"
    )


def regulations(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..regulations import run

    payload = run(ctx.local(task["pack"]), ctx.local(task["project"]), ctx.root / task["sources"], folder)
    return Outcome(
        "pass" if payload["supported_checks_pass"] else "pending",
        "Selected jurisdiction checks only; whole-project regulatory compliance not established. "
        + ", ".join((r["id"] + ": " + r["status"] for r in payload["checks"])),
    )


HANDLERS = {
    "water_pipe_regulations": water_pipe_regulations,
    "hvac_regulations": hvac_regulations,
    "lighting_regulations": lighting_regulations,
    "electrical_regulations": electrical_regulations,
    "regulations": regulations,
}
