"""Fitting selection, duct chains and tee analysis."""

from .context import Execution, Outcome


def tee_selection(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..tee_selection import run

    payload = run(ctx.local(task["catalogue"]), folder)
    return Outcome("pass" if payload["calculated_checks_pass"] else "fail", payload["scope"])


def duct_fitting_data(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome("pending", "upstream saved chain did not pass; fitting data not executed")
    from ..duct_fitting_data import run

    producer = ctx.producer(parent)
    payload = run(ctx.local(producer["project"]), ctx.out / parent, ctx.local(task["basis"]), folder)
    return Outcome("pending", payload["scope"])


def duct_chain_analysis(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome("pending", "upstream saved chain did not pass; analysis not executed")
    from ..duct_chain_analysis import run

    producer = ctx.producer(parent)
    payload = run(ctx.local(producer["project"]), ctx.out / parent, folder)
    return Outcome(
        "pass" if payload["pressure_budget_complete"] is True else "pending",
        payload["scope"]
        + "; "
        + str(len(payload["missing_fitting_path_losses"]))
        + " fitting paths lack source loss data",
    )


def duct_fitting_chain(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..duct_fitting_chain import run

    payload = run(ctx.local(task["project"]), folder)
    return Outcome(
        "pass" if payload["chain_checks_pass"] else "fail",
        payload.get("scope", payload.get("reason", "source chain did not pass")),
    )


def rectangular_tee_transitions(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..rectangular_tee_transitions import run

    payload = run(ctx.local(task["project"]), folder)
    return Outcome("pass" if payload["assembly_checks_pass"] else "fail", payload["scope"])


def rectangular_transition(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..rectangular_transition import run

    payload = run(ctx.local(task["project"]), folder)
    return Outcome("pass" if payload["geometry_checks_pass"] else "fail", payload["scope"])


def rectangular_tee_assembly(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..rectangular_tee_assembly import run

    payload = run(ctx.local(task["tee_spec"]), ctx.local(task["assembly_spec"]), folder)
    return Outcome("pass" if payload["assembly_checks_pass"] else "fail", payload["scope"])


def rectangular_tee(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..rectangular_tee import run

    payload = run(ctx.local(task["project"]), folder)
    return Outcome("pass" if payload["geometry_checks_pass"] else "fail", payload["scope"])


def tee_assembly(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..tee_assembly import run

    payload = run(ctx.local(task["tee_spec"]), ctx.local(task["assembly_spec"]), folder)
    return Outcome("pass" if payload["assembly_checks_pass"] else "fail", payload["scope"])


def tee_drawing(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome("pending", "upstream tee assembly did not pass; drawing not executed")
    from ..tee_drawing import run

    producer = ctx.producer(parent)
    if producer["kind"] == "tee_selection":
        from ..tee_selection import selected_paths

        selected = selected_paths(ctx.out / parent, ctx.local(producer["catalogue"]))
        payload = run(*selected, folder)
    else:
        payload = run(
            ctx.out / parent / "assembly.ifc",
            ctx.local(producer["tee_spec"]),
            ctx.local(producer["assembly_spec"]),
            folder,
        )
    return Outcome("pass" if payload["saved_geometry_identity_pass"] else "fail", payload["scope"])


def tee_analysis(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome("pending", "upstream tee assembly did not pass; diagnostic not executed")
    if task["kind"] == "tee_split":
        from ..tee_split import run
    elif task["kind"] == "tee_pressure":
        from ..tee_pressure import run
    else:
        from ..tee_losses import run
    producer = ctx.producer(parent)
    arguments = [
        ctx.out / parent / "assembly.ifc",
        ctx.local(producer["tee_spec"]),
        ctx.local(producer["assembly_spec"]),
        ctx.local(task["basis"]),
    ]
    if task["kind"] == "tee_split":
        arguments.append(ctx.local(task["control"]))
    payload = run(*arguments, folder)
    return Outcome(
        "pass"
        if payload.get("calculated_checks_pass", payload.get("diagnostic_executed", False))
        else "fail",
        payload.get(
            "scope",
            "saved-assembly signed coefficient diagnostic only; full network balance and correlation applicability pending",
        ),
    )


HANDLERS = {
    "tee_selection": tee_selection,
    "duct_fitting_data": duct_fitting_data,
    "duct_chain_analysis": duct_chain_analysis,
    "duct_fitting_chain": duct_fitting_chain,
    "rectangular_tee_transitions": rectangular_tee_transitions,
    "rectangular_transition": rectangular_transition,
    "rectangular_tee_assembly": rectangular_tee_assembly,
    "rectangular_tee": rectangular_tee,
    "tee_assembly": tee_assembly,
    "tee_drawing": tee_drawing,
    "tee_losses": tee_analysis,
    "tee_pressure": tee_analysis,
    "tee_split": tee_analysis,
}
