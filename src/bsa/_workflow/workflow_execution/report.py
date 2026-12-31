"""Collect per-task evidence and write the review matrix without granting design acceptance."""

import json

from ..engine import ProjectError
from ..source_refs import file_hash as digest
from ..workflow_artifacts import requirement_support
from ..workflow_bindings import (
    inventory_source_bindings,
    regulatory_source_bindings,
    three_phase_model_bindings,
    three_phase_rule_bindings,
)
from ..workflow_methods import BIM_TASKS, BIM_VERIFICATION
from ..workflow_sources import plan_documents
from .context import Execution, Outcome, changed, file_hashes


def record_task(ctx: Execution, task: dict, outcome: Outcome) -> None:
    task_id = task["id"]
    folder = ctx.out / task_id
    row = dict(kind=task["kind"], status=outcome.status, scope=outcome.scope)
    if task["kind"] == "duct_sheet":
        row["writer"] = task.get("writer", "builtin")
    ctx.tasks[task_id] = row
    ctx.evidence[task_id] = (
        [f.relative_to(ctx.out).as_posix() for f in folder.rglob("*") if f.is_file()]
        if folder.exists()
        else []
    )
    if outcome.status == "pass" and any(
        child["kind"] == "module_exchange" and child.get("depends_on") == task_id
        for child in ctx.plan["tasks"]
    ):
        ctx.runtime_inputs.update(file_hashes(folder))


def _matrix(ctx: Execution, source_rows: dict) -> list[dict]:
    matrix = []
    for requirement in ctx.plan["requirements"]:
        task = ctx.tasks[requirement["task"]]
        source = source_rows[requirement["passage"]]
        row = dict(
            **requirement,
            execution_status=task["status"],
            acceptance_status="pending review",
            source_locator={k: v for k, v in source.items() if k not in ("id", "text")},
            execution_scope=task["scope"],
            evidence=ctx.evidence[requirement["task"]],
        )
        if requirement.get("supporting_tasks"):
            names = [name for files in ctx.evidence.values() for name in files]
            row["supporting_evidence"] = requirement_support(requirement, ctx.tasks, names)
        matrix.append(row)
    return matrix


def write_report(ctx: Execution) -> dict:
    unchanged = not changed(ctx.inputs)
    sources = {x["id"]: x for x in plan_documents(ctx.root, ctx.plan)["passages"]}
    if ctx.reuse_record is not None:
        from ..changes.workflow import verify as verify_reuse

        verify_reuse(ctx.reuse_record, ctx.source, ctx.out, ctx.tasks)

    tasks = ctx.plan["tasks"]
    matrix = _matrix(ctx, sources)
    result = dict(
        source_plan=dict(path=str(ctx.source), sha256=digest(ctx.source)),
        inputs=ctx.inputs,
        runtime_inputs=ctx.runtime_inputs,
        requirements_inventory=ctx.requirements_inventory,
        module_selection=ctx.module_selection,
        inputs_unchanged=unchanged,
        tasks=ctx.tasks,
        requirements=matrix,
        unresolved_inputs=ctx.plan.get("unresolved_inputs", []),
        three_phase_source_bindings=three_phase_rule_bindings(tasks),
        three_phase_model_bindings=three_phase_model_bindings(ctx.root, tasks) if unchanged else [],
        regulatory_source_bindings=regulatory_source_bindings(tasks, ctx.root) if unchanged else [],
        inventory_source_bindings=inventory_source_bindings(tasks, ctx.root) if unchanged else [],
        artifact_hashes={
            f.relative_to(ctx.out).as_posix(): digest(f) for f in ctx.out.rglob("*") if f.is_file()
        },
        execution_pass=unchanged and all(x["status"] == "pass" for x in ctx.tasks.values()),
        design_accepted=False,
        acceptance_note="Host agent must compare each artifact to the complete acceptance text; execution is not engineering acceptance",
    )
    if any(t["kind"] in BIM_TASKS and t["status"] == "pass" for t in ctx.tasks.values()):
        result["bim_verification"] = BIM_VERIFICATION
    if ctx.reuse_record is not None:
        result["reuse"] = ctx.reuse_record
    if ctx.requirements_inventory is not None:
        from ..requirements_binding import verify_report as verify_requirements

        verify_requirements(result, ctx.source)
    from ..workflow_report import render

    if ctx.knowledge_ownership is not None:
        result["knowledge_input_ownership"] = ctx.knowledge_ownership
    index = ctx.out / "index.html"
    index.write_text(render(result), encoding="utf-8")
    result["artifact_hashes"]["index.html"] = digest(index)
    (ctx.out / "workflow.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    if not unchanged:
        raise ProjectError("source inputs changed during workflow")
    return result
