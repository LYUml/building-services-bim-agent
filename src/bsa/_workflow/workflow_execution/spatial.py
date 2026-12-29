"""Spatial terminal authoring, coordination and room analysis."""

from .context import Execution, Outcome


def spatial_terminal(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome("pending", "upstream spatial BIM prerequisite did not pass;task not executed")
    if task["kind"] == "spatial_terminal_ifc":
        from ..spatial_terminal_ifc import run as author_terminals
        from ..spatial_terminal_ifc import verify as verify_authored_terminals

        payload = author_terminals(
            ctx.out / parent / "terminal-performance.json", ctx.local(task["basis"]), folder
        )
        verify_authored_terminals(folder)
        ctx.runtime_inputs.update(payload["inputs"])
        return Outcome(
            "pass",
            "Saved source-classified envelopes and original IFC entities verified;complete design pending",
        )
    if task["kind"] == "spatial_terminal_inlets":
        from ..spatial_terminal_inlets import run as add_inlets
        from ..spatial_terminal_inlets import verify as verify_inlets

        payload = add_inlets(ctx.out / parent / "terminal-ifc.json", ctx.local(task["basis"]), folder)
        verify_inlets(folder)
        ctx.runtime_inputs.update(payload["inputs"])
        return Outcome(
            "pass",
            "Saved logical inlet ownership,position,axis and system verified;physical connections remain pending",
        )
    if task["kind"] == "spatial_terminal_stubs":
        from ..spatial_terminal_stubs import run as add_stubs
        from ..spatial_terminal_stubs import verify as verify_stubs

        payload = add_stubs(ctx.out / parent / "terminal-inlets.json", ctx.local(task["basis"]), folder)
        verify_stubs(folder)
        ctx.runtime_inputs.update(payload["inputs"])
        return Outcome(
            "pass",
            "Hollow short-stub bodies and directed inlet links verified;upstream boundaries and full design remain unresolved",
        )
    from ..spatial_terminal_coordination import run as coordinate_terminals
    from ..spatial_terminal_coordination import verify as verify_terminal_coordination

    parent_task = ctx.producer(parent)
    filename = {
        "spatial_terminal_ifc": "terminal-ifc.json",
        "spatial_terminal_inlets": "terminal-inlets.json",
        "spatial_terminal_stubs": "terminal-stubs.json",
    }[parent_task["kind"]]
    payload = coordinate_terminals(ctx.out / parent / filename, ctx.local(task["policy"]), folder)
    verify_terminal_coordination(folder)
    ctx.runtime_inputs.update(payload["inputs"])
    return Outcome(payload["summary"]["status"], payload["summary"]["scope"])


def spatial_terminal_native(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome("pending", "upstream spatial drawing did not pass;native execution not started")
    if not ctx.host.autocad:
        return Outcome("pending", "AutoCAD runtime not supplied;spatial native adapter not executed")
    from ..spatial_terminal_native import run as native_spatial
    from ..spatial_terminal_native import verify as verify_native_spatial

    payload = native_spatial(
        ctx.out / parent / "drawing.json", ctx.local(task["settings"]), folder, ctx.host.autocad
    )
    verify_native_spatial(folder)
    ctx.runtime_inputs.update(payload["inputs"])
    return Outcome(
        "pass",
        "Saved native geometry and fixed-scale plot reference match;visual and engineering acceptance remain pending",
    )


def spatial_terminal_drawing(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome("pending", "upstream terminal allocation did not pass;drawing not executed")
    from ..spatial_terminal_drawing import run as draw_terminals

    payload = draw_terminals(
        ctx.out / parent / "terminal-allocation.json", ctx.local(task["settings"]), folder
    )
    ctx.runtime_inputs.update(payload["inputs"])
    return Outcome("pass", payload["scope"])


def spatial_terminal_performance(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome("pending", "upstream terminal allocation did not pass;performance not executed")
    from ..spatial_terminal_performance import run as terminal_points

    payload = terminal_points(ctx.out / parent / "terminal-allocation.json", ctx.local(task["basis"]), folder)
    ctx.runtime_inputs.update(payload["inputs"])
    return Outcome(
        "pass" if payload["calculation"]["status"] == "calculated" else "pending",
        payload["calculation"]["scope"],
    )


def spatial_air_allocation(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome(
            "pending", "upstream spatial air balance did not pass;terminal allocation not executed"
        )
    from ..spatial_air_allocation import run as allocate_spaces

    payload = allocate_spaces(ctx.out / parent / "air-balance.json", ctx.local(task["basis"]), folder)
    ctx.runtime_inputs.update(payload["inputs"])
    return Outcome("pass", payload["calculation"]["scope"])


def spatial_air_balance(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome("pending", "upstream neutral geometry did not pass;air balance not executed")
    from ..spatial_air_balance import run as balance_spaces
    from ..workflow_modules import result_path

    producer = ctx.producer(parent)
    payload = balance_spaces(result_path(ctx.out, producer), ctx.local(task["basis"]), folder)
    return Outcome("pass", payload["calculation"]["scope"])


def spatial_lighting_rules(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome(
            "pending", "upstream neutral geometry did not pass;spatial lighting rules not executed"
        )
    from ..spatial_lighting_rules import run as check_spatial_lighting
    from ..spatial_lighting_rules import verify as verify_spatial_rules
    from ..workflow_modules import result_path

    producer = ctx.producer(parent)
    payload = check_spatial_lighting(
        result_path(ctx.out, producer),
        ctx.local(task["basis"]),
        ctx.local(task["pack"]),
        ctx.root / task["sources"],
        folder,
    )
    verify_spatial_rules(folder)
    ctx.outputs.spatial_rule.append(folder)
    ctx.runtime_inputs.update(payload["inputs"])
    return Outcome(payload["status"], payload["scope"])


HANDLERS = {
    "spatial_terminal_ifc": spatial_terminal,
    "spatial_terminal_inlets": spatial_terminal,
    "spatial_terminal_stubs": spatial_terminal,
    "spatial_terminal_coordination": spatial_terminal,
    "spatial_terminal_native": spatial_terminal_native,
    "spatial_terminal_drawing": spatial_terminal_drawing,
    "spatial_terminal_performance": spatial_terminal_performance,
    "spatial_air_allocation": spatial_air_allocation,
    "spatial_air_balance": spatial_air_balance,
    "spatial_lighting_rules": spatial_lighting_rules,
}
