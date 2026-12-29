"""Fan research, selection, operating points and regulatory checks."""

from pathlib import Path

from ..engine import ProjectError
from .context import Execution, Outcome, changed, file_hashes


def _study_inputs(ctx: Execution, parent: str) -> tuple[Path, Path, Path, Path, Path]:
    """Resolve the saved network, model, binding, IFC and analysis as one producer set."""
    producer = ctx.producer(parent)
    base = ctx.out / parent
    if producer["kind"] == "rectangular_model_design":
        model = base / "selected-model.json"
        base = base / "selected-coordination"
    else:
        model = ctx.local(producer["model"])
    return (
        base / "network-input.json",
        model,
        ctx.local(producer["binding"]),
        base / "bim/model.ifc",
        base / "analysis/network.json",
    )


def tcf_fan_research(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome(
            "pending", "upstream native rectangular study did not pass; source fan research not executed"
        )
    from ..tcf_fan_research import run

    payload = run(
        *_study_inputs(ctx, parent),
        ctx.local(task["pdf"]),
        ctx.local(task["extraction"]),
        ctx.local(task["basis"]),
        folder,
        ctx.host.pdf2plot_python,
    )
    if changed(ctx.pins.rectangular[parent]):
        raise ProjectError("native producer changed during source fan research")
    status = payload["status"]
    reason = payload["scope"] + "; unresolved: " + "; ".join(payload["pending"])
    ctx.pins.rectangular[task["id"]] = file_hashes(folder)
    return Outcome(status, reason)


def fan_mechanical_limits(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome("pending", "upstream fan selection did not pass; mechanical check not executed")
    from ..fan_mechanical_limits import run
    from ..rectangular_fan_selection import selected_input

    selection = ctx.producer(parent)
    curve = selected_input(
        ctx.out / parent,
        *_study_inputs(ctx, selection["depends_on"]),
        ctx.local(selection["catalogue"]),
    )
    payload = run(ctx.local(task["record"]), ctx.local(task["pdf"]), curve, ctx.local(task["basis"]), folder)
    if changed(ctx.pins.rectangular[parent]):
        raise ProjectError("fan selection changed during mechanical check")
    status = payload["status"]
    reason = payload["scope"]
    ctx.pins.rectangular[task["id"]] = file_hashes(folder)
    return Outcome(status, reason)


def rectangular_fan_selection(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome(
            "pending", "upstream rectangular native study did not pass; fan selection not executed"
        )
    from ..rectangular_fan_selection import run

    payload = run(
        *_study_inputs(ctx, parent),
        ctx.local(task["catalogue"]),
        folder,
    )
    if changed(ctx.pins.rectangular[parent]):
        raise ProjectError("rectangular producer changed during fan selection")
    status = payload.get("status", "pass" if payload["calculated_checks_pass"] else "fail")
    reason = payload["scope"]
    ctx.pins.rectangular[task["id"]] = file_hashes(folder)
    return Outcome(status, reason)


def circular_fan_metadata(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    dependency = task["depends_on"]
    if ctx.tasks[dependency]["status"] != "pass":
        return Outcome("pending", "upstream fan duty did not pass; no calculated BIM state fabricated")
    from ..circular_fan_metadata import run

    payload = run(ctx.out / dependency, folder)
    return Outcome("pass" if payload["calculated_checks_pass"] else "fail", payload["scope"])


def circular_fan_selection(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    dependency = task["depends_on"]
    if ctx.tasks[dependency]["status"] != "pass":
        return Outcome("pending", "upstream local pressure did not pass; fan screening not executed")
    from ..circular_fan_selection import run

    payload = run(ctx.out / dependency, ctx.local(task["catalogue"]), folder)
    return Outcome(payload["status"], payload["scope"])


def circular_fan_operating_point(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    dependency = task["depends_on"]
    if ctx.tasks[dependency]["status"] != "pass":
        return Outcome(
            "pending", "upstream pressure/selection did not pass; fan operating point not executed"
        )
    producer = ctx.producer(dependency)
    if producer["kind"] == "circular_fan_selection":
        from ..circular_fan_selection import run_selected

        payload = run_selected(
            ctx.out / dependency, ctx.out / producer["depends_on"], ctx.local(producer["catalogue"]), folder
        )
    else:
        from ..circular_fan import run

        payload = run(ctx.out / dependency, ctx.local(task["curve"]), folder)
    return Outcome("pass" if payload["calculated_checks_pass"] else "fail", payload["scope"])


def rectangular_fan_operating_point(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task.get("depends_on")
    if parent and ctx.tasks[parent]["status"] != "pass":
        return Outcome(
            "pending",
            "upstream rectangular native study/selection did not pass; fan intersection not executed",
        )
    if parent:
        from ..rectangular_fan_binding import run

        producer = ctx.producer(parent)
        if producer["kind"] == "module_analysis":
            from ..module_fan import run as solve_module_fan
            from ..workflow_modules import result_path

            payload = solve_module_fan(result_path(ctx.out, producer), ctx.local(task["curve"]), folder)
            ctx.outputs.module_fan.append(folder)
            ctx.runtime_inputs.update(payload["inputs"])
        else:
            selection = producer if producer["kind"] == "rectangular_fan_selection" else None
            native_parent = producer["depends_on"] if selection else parent
            args = _study_inputs(ctx, native_parent)
            if selection:
                from ..rectangular_fan_selection import selected_input

                curve = selected_input(ctx.out / parent, *args, ctx.local(selection["catalogue"]))
            else:
                curve = ctx.local(task["curve"])
            payload = run(*args, curve, folder)
    else:
        from ..rectangular_fan import run

        payload = run(ctx.local(task["project"]), ctx.local(task["curve"]), folder)
    status = "pass" if payload["calculated_checks_pass"] else "fail"
    reason = "Bounded total-pressure fan/system intersection with saved rectangular rerun; inherited selection is source/ranking reconstructed; fan equipment, motor/product and full acceptance pending"
    if parent and ctx.tasks[parent]["kind"] == "module_analysis":
        reason = "Source/native bound single-path fixed-speed fan intersection and selected rerun;declared curve/free-flow applicability,product,electrical,installation and full acceptance pending"
    if parent in ctx.pins.rectangular and changed(ctx.pins.rectangular[parent]):
        raise ProjectError("rectangular producer artifacts changed during fan intersection")
    ctx.pins.rectangular[task["id"]] = file_hashes(folder)
    return Outcome(status, reason)


def rectangular_fan_regulations(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome("pending", "upstream rectangular native study did not pass; fan rule not executed")
    from ..rectangular_fan_regulations import run

    payload = run(
        *_study_inputs(ctx, parent),
        ctx.local(task["basis"]),
        ctx.local(task["pack"]),
        ctx.root / task["sources"],
        folder,
    )
    status = payload["status"]
    reason = payload["scope"]
    ctx.pins.rectangular[task["id"]] = file_hashes(folder)
    return Outcome(status, reason)


HANDLERS = {
    "rectangular_fan_regulations": rectangular_fan_regulations,
    "tcf_fan_research": tcf_fan_research,
    "fan_mechanical_limits": fan_mechanical_limits,
    "rectangular_fan_selection": rectangular_fan_selection,
    "circular_fan_metadata": circular_fan_metadata,
    "circular_fan_selection": circular_fan_selection,
    "circular_fan_operating_point": circular_fan_operating_point,
    "rectangular_fan_operating_point": rectangular_fan_operating_point,
}
