"""Module exchange, rule providers and reusable engineering data."""

from ..workflow_artifacts import result_path
from .context import Execution, Outcome


def knowledge(ctx: Execution, task: dict) -> Outcome:
    if task.get("depends_on") and ctx.tasks[task["depends_on"]]["status"] != "pass":
        return Outcome("pending", "upstream knowledge index did not pass; lookup not executed")
    from ..knowledge.workflow import run as run_knowledge

    payload = run_knowledge(ctx.root, ctx.plan, task, ctx.out)
    return Outcome("pass", payload["scope"])


def engineering_data(ctx: Execution, task: dict) -> Outcome:
    if ctx.tasks[task["depends_on"]]["status"] != "pass":
        return Outcome("pending", "upstream module did not pass;common data not exported")
    from ..engineering_data.workflow import run as export_common_data

    payload = export_common_data(ctx.root, ctx.plan, task, ctx.out)
    return Outcome("pass", payload["scope"])


def module_electrical_native(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    if ctx.tasks[task["depends_on"]]["status"] != "pass":
        return Outcome("pending", "upstream electrical rule check did not pass;native schematic not executed")
    if not ctx.host.autocad:
        return Outcome("pending", "AutoCAD executable not supplied for module electrical schematic")
    from ..module_electrical_native import run as native_electrical

    payload = native_electrical(ctx.out / task["depends_on"], folder, ctx.host.autocad)
    ctx.runtime_inputs.update(payload["inputs"])
    return Outcome("pass", payload["scope"])


def module_electrical_rules(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome("pending", "upstream electrical analysis did not pass;rules not executed")
    from ..module_electrical_rules import run as check_electrical_rules
    from ..module_electrical_rules import verify as verify_electrical_rules

    producer = ctx.producer(parent)
    args = (
        result_path(ctx.out, producer),
        ctx.local(task["topology"]),
        ctx.local(task["basis"]),
        ctx.local(task["pack"]),
        ctx.root / task["sources"],
        folder,
    )
    from ..workflow_modules import selected_rule_provider

    selected = selected_rule_provider(task, ctx.module_selection)
    if selected:
        from ..module_electrical_rules import run_registered

        payload = run_registered(*args, disabled=selected in ctx.module_selection["disabled_providers"])
    else:
        payload = check_electrical_rules(*args)
    verify_electrical_rules(folder)
    ctx.runtime_inputs.update(payload["inputs"])
    return Outcome(payload["status"], payload["scope"])


def module_water_rules(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome("pending", "upstream native water analysis did not pass;water rules not executed")
    from ..module_water_rules import run as check_water_rules
    from ..module_water_rules import verify as verify_water_rules

    producer = ctx.producer(parent)
    args = (
        result_path(ctx.out, producer),
        ctx.local(task["basis"]),
        ctx.local(task["pack"]),
        ctx.root / task["sources"],
        folder,
    )
    from ..workflow_modules import selected_rule_provider

    selected = selected_rule_provider(task, ctx.module_selection)
    if selected:
        from ..module_water_rules import run_registered

        payload = run_registered(*args, disabled=selected in ctx.module_selection["disabled_providers"])
    else:
        payload = check_water_rules(*args)
    verify_water_rules(folder)
    ctx.outputs.water_rule.append(folder)
    ctx.runtime_inputs.update(payload["inputs"])
    return Outcome(payload["status"], payload["scope"])


def module_thermal_project(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    parent = task["depends_on"]
    if ctx.tasks[parent]["status"] != "pass":
        return Outcome(
            "pending", "upstream spatial module " + parent + " did not pass;thermal preparation not executed"
        )
    from ..module_thermal import run as inherit_thermal
    from ..module_thermal import verify as verify_thermal

    producer = ctx.producer(parent)
    payload = inherit_thermal(
        result_path(ctx.out, producer), ctx.local(task["project"]), ctx.local(task["binding"]), folder
    )
    verify_thermal(folder)
    ctx.outputs.thermal.append(folder)
    ctx.runtime_inputs.update(payload["inputs"])
    return Outcome("pass", payload["scope"])


def module_request(ctx: Execution, task: dict) -> Outcome:
    folder = ctx.out / task["id"]
    from ..modules import run as run_module
    from ..modules import verify_result as verify_module

    provider_id = ctx.host.module_providers.get(task["id"], task["provider"])
    parent = task.get("depends_on")
    if parent and ctx.tasks[parent]["status"] != "pass":
        return Outcome(
            "pending", "upstream IFC producer " + parent + " did not pass;module exchange not executed"
        )
    from ..workflow_modules import materialize

    request = (
        materialize(task, ctx.plan["tasks"], ctx.root, ctx.out, authoring=ctx.pins.authoring) if parent else ctx.local(task["request"])
    )
    reused = False
    if ctx.reuse_record is not None:
        from ..changes.workflow import copy as copy_reused
        from ..changes.workflow import eligible as reuse_eligible

        reused = reuse_eligible(
            ctx.reuse_record,
            task,
            provider_id,
            ctx.module_selection["disabled_providers"],
            ctx.host.module_runtime,
        )
    if reused:
        payload = copy_reused(ctx.reuse_record, task, ctx.source, ctx.out)
    else:
        payload = run_module(
            request,
            provider_id,
            folder / "exchange" if parent else folder,
            runtime=ctx.host.module_runtime,
            disabled=provider_id in ctx.host.disabled_module_providers,
        )
    path = result_path(ctx.out, task)
    if task["kind"] == "module_authoring" and payload["execution"]["status"] == "completed":
        from .. import ifc_model_evidence
        from ..module_runtime import VerifiedResult
        from ..project_inputs import same_json

        checked = VerifiedResult(path, ifc_model_evidence)
        if payload["request"]["path"] != str(request) or not same_json(checked.check(path), payload):
            raise ValueError("Saved IFC producer differs from its issued request or result")
        ctx.pins.authoring[path] = checked
    else:
        verify_module(path)
    ctx.outputs.module.append(path)
    ctx.runtime_inputs.update(payload["inputs"])
    from ..workflow_modules import execution_status

    status = execution_status(payload, task["kind"])
    reason = "Module execution " + payload["execution"]["status"] + ";" + payload["acceptance"]["scope"]
    if task["kind"] == "module_analysis" and payload["execution"]["status"] == "completed":
        reason += ";numerical checks " + status
    if reused:
        reason += ";verified numerical reuse, no acceptance transferred"
    return Outcome(status, reason)


HANDLERS = {
    "knowledge_index": knowledge,
    "knowledge_query": knowledge,
    "engineering_data": engineering_data,
    "module_electrical_native": module_electrical_native,
    "module_electrical_rules": module_electrical_rules,
    "module_water_rules": module_water_rules,
    "module_thermal_project": module_thermal_project,
    "module_exchange": module_request,
    "module_authoring": module_request,
    "module_analysis": module_request,
}
