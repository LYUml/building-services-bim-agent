"""Validate and pin a workflow, dispatch one task at a time, then collect evidence."""

from pathlib import Path

from ..engine import ProjectError
from ..source_refs import file_hash as digest
from ..workflow_sources import local_path
from .context import Execution, Hashes, Host, Outcome
from .guards import blocked_outcome, check_concept_outputs, check_inputs, verify_outputs
from .registry import HANDLERS
from .report import record_task, write_report


def _runtime_inputs(host: Host, root: Path, tasks: list[dict]) -> Hashes:
    from ..drawing_access import needs_graphviz

    paths = []
    if host.honeybee_python:
        paths.append(Path(host.honeybee_python).resolve())
    native_kinds = {
        "drawing_document",
        "concept_section",
        "duct_sheet_native",
        "ifc_views_native",
        "spatial_terminal_native",
    }
    if host.autocad and any(task["kind"] in native_kinds for task in tasks):
        paths.append(Path(host.autocad).resolve())
    if host.graphviz and any(
        task["kind"] == "drawing_document" and needs_graphviz(local_path(root, task["project"]))
        for task in tasks
    ):
        paths.append(Path(host.graphviz).resolve())
    return {str(path): digest(path) for path in paths}


def _prepare(source: Path, out: Path, host: Host, requirements_result, reuse_checkpoint) -> Execution:
    from .. import workspace
    from ..workflow_validation import validate_plan

    if not workspace.allowed(source) or not workspace.intake_output(out):
        raise ProjectError("Explicit selected workflow input and output workspace required")
    plan, inputs = validate_plan(source)
    inputs.add(source)
    tasks = plan["tasks"]

    inventory = None
    if requirements_result is not None:
        from ..requirements_binding import bind

        inventory, pins = bind(source, requirements_result)
        inputs.update(Path(path) for path in pins)

    from ..workflow_modules import host_selection, selection_inputs

    selection = host_selection(tasks, host.module_providers, host.disabled_module_providers)
    inputs.update(selection_inputs(tasks, source.parent, selection))

    reuse = None
    if reuse_checkpoint is not None:
        from ..changes.workflow import pins as reuse_pins
        from ..changes.workflow import prepare as prepare_reuse

        if any(task["id"] == "_reuse" for task in tasks):
            raise ProjectError("Selective replay reserves the _reuse task namespace")
        reuse = prepare_reuse(Path(reuse_checkpoint), source)
        inputs.update(reuse_pins(Path(reuse_checkpoint)))

    runtime_inputs = _runtime_inputs(host, source.parent, tasks)
    if any(out == f or out in f.parents for f in inputs):
        raise ProjectError("run output must not contain inputs")
    before = {str(f): digest(f) for f in inputs}
    ownership = None
    if any(task["kind"] in ("knowledge_index", "knowledge_query") for task in tasks):
        from ..knowledge.workflow import input_ownership

        ownership = input_ownership(source.parent, plan, before)
    out.mkdir(parents=True, exist_ok=False)
    return Execution(
        source=source,
        plan=plan,
        out=out,
        host=host,
        inputs=before,
        runtime_inputs=runtime_inputs,
        module_selection=selection,
        requirements_inventory=inventory,
        reuse_record=reuse,
        knowledge_ownership=ownership,
    )


def _run_task(ctx: Execution, task: dict) -> Outcome:
    try:
        verify_outputs(ctx)
        check_inputs(ctx, task)
        outcome = blocked_outcome(ctx, task)
        if outcome is None:
            outcome = HANDLERS[task["kind"]](ctx, task)
        check_concept_outputs(ctx, task, outcome)
        return outcome
    except Exception as exc:
        # Keep an adapter failure visible in the matrix and let independent tasks run.
        return Outcome("fail", f"{type(exc).__name__}: {exc}")


def execute(
    plan,
    out,
    energyplus=None,
    autocad=None,
    radiance_bin=None,
    ifcmcp_python=None,
    three_phase_python=None,
    graphviz=None,
    pdf2plot_python=None,
    honeybee_python=None,
    module_providers=None,
    module_runtime=None,
    disabled_module_providers=(),
    requirements_result=None,
    reuse_checkpoint=None,
    *,
    fds_release=None,
):
    """Execute a source-linked plan using only the caller's trusted host options."""
    host = Host(
        energyplus=energyplus,
        autocad=autocad,
        radiance_bin=radiance_bin,
        ifcmcp_python=ifcmcp_python,
        three_phase_python=three_phase_python,
        graphviz=graphviz,
        pdf2plot_python=pdf2plot_python,
        honeybee_python=honeybee_python,
        fds_release=fds_release,
        module_providers=module_providers or {},
        module_runtime=module_runtime or {},
        disabled_module_providers=disabled_module_providers,
    )
    ctx = _prepare(plan.resolve(), out.resolve(), host, requirements_result, reuse_checkpoint)
    for task in ctx.plan["tasks"]:
        record_task(ctx, task, _run_task(ctx, task))
    verify_outputs(ctx, final=True)
    return write_report(ctx)
