"""Validate the plan envelope, ordered task inputs and requirement coverage."""

import re
from pathlib import Path

from ..engine import ProjectError
from ..workflow_bindings import (
    inventory_source_bindings,
    regulatory_source_bindings,
    three_phase_model_bindings,
    three_phase_rule_bindings,
)
from ..workflow_sources import local_path, plan_documents, read_json
from .context import ValidationContext
from .registry import VALIDATORS


def _validate_tasks(context: ValidationContext) -> set[str]:
    prior = context.prior
    for task in context.plan["tasks"]:
        if (
            not isinstance(task, dict)
            or not isinstance(task.get("id"), str)
            or not re.fullmatch(r"[A-Za-z0-9_-]+", task["id"])
            or task["id"] in prior
        ):
            raise ProjectError("task ids must be unique path-safe strings")
        kind = task.get("kind")

        if not isinstance(kind, str) or kind not in VALIDATORS:
            raise ProjectError("unknown task adapter")
        for check in VALIDATORS[kind]:
            check(task, context)
        prior[task["id"]] = task
    return set(prior)


def _validate_requirements(requirements, source, dispositions, ids):
    seen = set()
    cited = set()
    for requirement in requirements:
        if (
            not isinstance(requirement, dict)
            or not isinstance(requirement.get("id"), str)
            or not requirement["id"]
            or requirement["id"] in seen
        ):
            raise ProjectError("unique requirement ids required")
        seen.add(requirement["id"])
        passage = requirement.get("passage")
        if not isinstance(passage, str) or passage not in source or dispositions[passage] != "requirement":
            raise ProjectError("invalid requirement source passage")
        if (
            not isinstance(requirement.get("quote"), str)
            or not requirement["quote"].strip()
            or requirement["quote"] not in source[passage]["text"]
        ):
            raise ProjectError("requirement quote does not match source")
        if requirement.get("task") not in ids:
            raise ProjectError("unknown requirement task")
        if not isinstance(requirement.get("acceptance"), str) or not requirement["acceptance"].strip():
            raise ProjectError("acceptance description required")
        supporting = requirement.get("supporting_tasks", [])
        if (
            not isinstance(supporting, list)
            or any(
                not isinstance(task, str) or task not in ids or task == requirement["task"]
                for task in supporting
            )
            or len(set(supporting)) != len(supporting)
        ):
            raise ProjectError("Supporting tasks must be unique known tasks distinct from primary task")
        cited.add(passage)
    if cited != {k for k, v in dispositions.items() if v == "requirement"}:
        raise ProjectError("requirement passage omitted from matrix")
    if {requirement["task"] for requirement in requirements} != ids:
        raise ProjectError("every task must map to a requirement")


def _validate_bindings(root, plan, source, tasks, ids):
    from ..input_issues import validate as validate_inputs

    validate_inputs(plan, source, ids)
    from ..module_water_rules import validate_gates

    validate_gates(tasks)
    from ..module_electrical_rules import validate_gates as validate_electrical_gates

    validate_electrical_gates(tasks)
    regulatory_source_bindings(tasks, root)
    inventory_source_bindings(tasks, root)
    three_phase_rule_bindings(tasks)
    three_phase_model_bindings(root, tasks)


def validate(path, *, verify_workflow):
    root = path.resolve().parent
    plan = read_json(path)
    if not isinstance(plan, dict) or type(plan.get("version")) is not int or plan.get("version") != 1:
        raise ProjectError("plan version 1 required")
    brief = local_path(root, plan.get("brief"))
    from ..documents import check_review

    document = plan_documents(root, plan)
    check_review(document, plan.get("document_review", {}))
    source = {x["id"]: x for x in document["passages"]}
    dispositions = plan.get("passage_dispositions")
    if not isinstance(dispositions, dict) or set(dispositions) != set(source):
        raise ProjectError("every brief passage needs an explicit requirement/context disposition")
    if any(v not in ("requirement", "context") for v in dispositions.values()):
        raise ProjectError("invalid passage disposition")
    tasks = plan.get("tasks")
    requirements = plan.get("requirements")
    if not isinstance(tasks, list) or not tasks or not isinstance(requirements, list) or not requirements:
        raise ProjectError("nonempty tasks and requirements required")
    inputs = {brief}
    records = plan.get("planning_records", [])
    if (
        not isinstance(records, list)
        or len(records) > 100
        or any(not isinstance(record, str) for record in records)
        or len(set(records)) != len(records)
    ):
        raise ProjectError("planning_records must list unique local review files")
    inputs.update(local_path(root, record) for record in records)
    inputs.update(Path(f) for f in document.get("supporting_files", []))

    ids = _validate_tasks(ValidationContext(root, plan, inputs, verify_workflow=verify_workflow))
    _validate_requirements(requirements, source, dispositions, ids)
    _validate_bindings(root, plan, source, tasks, ids)
    return plan, inputs
