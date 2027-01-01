"""Recheck inherited evidence and enforce execution gates before any adapter runs."""

from ..engine import ProjectError
from .context import Execution, Outcome, changed, file_hashes


def _verify_rules(ctx: Execution, tasks: list[dict]) -> None:
    from ..module_electrical_native import verify_workflow as verify_native
    from ..module_electrical_rules import verify_workflow as verify_electrical
    from ..module_water_rules import verify as verify_water

    for folder in ctx.outputs.water_rule:
        verify_water(folder)
    verify_electrical(tasks, ctx.out, ctx.root, ctx.tasks, ctx.module_selection)
    verify_native(tasks, ctx.out, ctx.tasks)


def _verify_spatial_and_fan(ctx: Execution) -> None:
    from ..module_fan import verify as verify_fan
    from ..spatial_lighting_rules import verify as verify_spatial

    for folder in ctx.outputs.spatial_rule:
        verify_spatial(folder)
    for folder in ctx.outputs.module_fan:
        verify_fan(folder)


def verify_outputs(ctx: Execution, *, final: bool = False) -> None:
    """Check only completed producers between tasks, then the full plan at handoff."""
    from ..module_thermal import verify as verify_thermal
    from ..modules import verify_result

    for path in ctx.outputs.module:
        checked = ctx.pins.authoring.get(path)
        if checked is not None:
            checked.check(path)
            if not final:
                continue
        verify_result(path)
        if checked is not None:
            checked.check(path)
    tasks = ctx.plan["tasks"]
    if any(task["kind"] in ("knowledge_index", "knowledge_query") for task in tasks):
        from ..knowledge.workflow import verify_outputs as verify_knowledge

        verify_knowledge(ctx.root, ctx.plan, ctx.out, ctx.tasks)
    if any(task["kind"] == "engineering_data" for task in tasks):
        from ..engineering_data.workflow import verify_outputs as verify_data

        verify_data(ctx.root, ctx.plan, ctx.out, ctx.tasks)
    for folder in ctx.outputs.thermal:
        verify_thermal(folder)

    if final:
        _verify_spatial_and_fan(ctx)
        _verify_rules(ctx, tasks)
    else:
        _verify_rules(ctx, [task for task in tasks if task["id"] in ctx.tasks])
        _verify_spatial_and_fan(ctx)


def check_inputs(ctx: Execution, task: dict) -> None:
    if any(changed(pins) for pins in ctx.pins.concept.values()):
        raise ProjectError("concept producer artifacts changed before downstream execution")
    if changed(ctx.runtime_inputs):
        raise ProjectError("explicit analysis/CAD runtime changed during workflow")
    if changed(ctx.inputs):
        raise ProjectError("workflow source changed before task execution; adapter not executed")
    for parent in [task.get("depends_on"), *task.get("requires_pass", [])]:
        if parent in ctx.pins.rectangular and changed(ctx.pins.rectangular[parent]):
            raise ProjectError("rectangular producer artifacts changed before consumer execution")


def blocked_outcome(ctx: Execution, task: dict) -> Outcome | None:
    from ..input_issues import blockers

    blocked = [name for name in task.get("requires_pass", []) if ctx.tasks[name]["status"] != "pass"]
    missing = blockers(ctx.plan, task["id"])
    if missing:
        reasons = ", ".join(f"{i['id']} ({i['kind']}): {i['description']}" for i in missing)
        return Outcome("pending", f"unresolved design inputs: {reasons}; adapter not executed")
    if blocked:
        reasons = ", ".join(f"{name} ({ctx.tasks[name]['status']})" for name in blocked)
        return Outcome("pending", f"required checks unresolved: {reasons}; adapter not executed")
    return None


def check_concept_outputs(ctx: Execution, task: dict, outcome: Outcome) -> None:
    if any(changed(pins) for pins in ctx.pins.concept.values()):
        raise ProjectError("concept producer artifacts changed during downstream execution")
    is_concept = task["kind"] == "concept_facade" or (task["kind"] == "bim" and task.get("concept_layout"))
    if outcome.status == "pass" and is_concept:
        ctx.pins.concept[task["id"]] = file_hashes(ctx.out / task["id"])
