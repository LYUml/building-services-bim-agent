"""CLI for project intake, interpreted handoff and source-linked workflows."""

import json
from pathlib import Path


# Only these engine paths are shared by handoff and direct workflow execution.
_ENGINE_PATHS = (
    "energyplus", "autocad", "radiance_bin", "ifcmcp_python",
    "three_phase_python", "graphviz", "pdf2plot_python", "honeybee_python",
)


def _execution_arguments(parser, *, workflow=False):
    for name in _ENGINE_PATHS:
        parser.add_argument("--" + name.replace("_", "-"), type=Path)
    if workflow:
        parser.add_argument("--requirements-result", type=Path)
        parser.add_argument("--fds-release", type=Path)
    parser.add_argument("--module-provider", action="append", default=[])
    parser.add_argument("--disable-module-provider", action="append", default=[])
    parser.add_argument("--moosas-upstream", type=Path)
    parser.add_argument("--moosas-deps", type=Path)


def _execution_options(args):
    from .workflow_modules import parse_provider_options

    runtime = {"upstream": args.moosas_upstream, "deps": args.moosas_deps}
    return {
        **{key: getattr(args, key) for key in _ENGINE_PATHS if getattr(args, key) is not None},
        "module_providers": parse_provider_options(args.module_provider),
        "disabled_module_providers": args.disable_module_provider,
        "module_runtime": {key: value for key, value in runtime.items() if value is not None},
    }


def configure(sub):
    start = sub.add_parser("project-start", help="Stage a brief and build the source interpretation handoff")
    start.add_argument("brief", type=Path)
    start.add_argument("--out", type=Path, required=True)
    start.add_argument("--supplement", type=Path, action="append", default=[])
    start.add_argument("--reference", type=Path, action="append", default=[])
    start.set_defaults(project_handler=_start)

    handoff = sub.add_parser("handoff", help="Execute an explicit source-bound host interpretation")
    handoff.add_argument("plan", type=Path)
    handoff.add_argument("interpretation", type=Path)
    handoff.add_argument("--target", type=Path, required=True)
    handoff.add_argument("--out", type=Path, required=True)
    _execution_arguments(handoff)
    handoff.set_defaults(project_handler=_handoff)

    verify = sub.add_parser(
        "handoff-verify", help="Reconstruct source and execution correspondence; not design acceptance"
    )
    verify.add_argument("out", type=Path)
    verify.set_defaults(project_handler=_verify_handoff)

    template = sub.add_parser("handoff-template", help="Prepare the exact blocked engineering interpretation contract")
    template.add_argument("plan", type=Path)
    template.add_argument("--out", type=Path, required=True)
    template.set_defaults(project_handler=_handoff_template)

    check = sub.add_parser("workflow-verify", help="Check saved workflow integrity without executing engines")
    check.add_argument("run", type=Path)
    check.set_defaults(project_handler=_verify_workflow)

    status = sub.add_parser("workflow-status", help="Inspect source-bound execution blockers without rerunning")
    status.add_argument("plan", type=Path)
    status.add_argument("run", type=Path)
    status.set_defaults(project_handler=_workflow_status)


def configure_workflow(sub):
    """Register execution separately to preserve the top-level help order."""
    workflow = sub.add_parser("workflow", help="Execute a source-linked plan and retain dependency diagnosis")
    workflow.add_argument("plan", type=Path)
    workflow.add_argument("--out", type=Path, required=True)
    workflow.add_argument("--review", type=Path, help="Create a pending delivery review outside the run directory")
    _execution_arguments(workflow, workflow=True)
    workflow.set_defaults(project_handler=_workflow)


def _start(args):
    from .project_start import start

    result = start(args.brief, args.out, supplements=args.supplement, references=args.reference)
    keys = ("status", "effective_plan", "interpretation_template_ready", "stage_errors", "design_accepted")
    print(json.dumps({key: result[key] for key in keys}, indent=2))
    return 2


def _handoff_template(args):
    from .engineering_handoff import template

    print(json.dumps(template(args.plan, args.out), indent=2))
    return 2


def _handoff(args):
    from .engineering_handoff import run

    result = run(args.plan, args.interpretation, args.target, args.out, execute_options=_execution_options(args))
    keys = ("status", "stages", "stage_errors", "design_accepted")
    print(json.dumps({key: result[key] for key in keys}, indent=2))
    return 2


def _verify_handoff(args):
    from .engineering_handoff import verify

    print(json.dumps(verify(args.out), indent=2))
    return 0


def _verify_workflow(args):
    from .workflow import verify

    result = verify(args.run)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["integrity_pass"] else 2


def _workflow_status(args):
    from .workflow_status import diagnose

    result = diagnose(args.plan, args.run)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["execution_pass"] else 2


def _workflow(args):
    from .workflow import execute
    from .workflow_status import diagnose

    options = _execution_options(args)
    if args.review is not None:
        from . import workspace
        from .engine import ProjectError

        review = args.review.resolve()
        if not workspace.intake_output(review):
            raise ProjectError("Explicit selected delivery review output workspace required")
        if review.exists() or review == args.plan.resolve() or review.is_relative_to(args.out.resolve()):
            raise ProjectError("review must be a new file outside the plan/run artifacts")
    execute(
        args.plan, args.out, requirements_result=args.requirements_result,
        fds_release=args.fds_release, **options,
    )
    diagnosis = diagnose(args.plan, args.out)
    # Separate from immutable task artifacts because diagnosis binds workflow.json.
    diagnosis_file = args.out / "diagnosis.json"
    with diagnosis_file.open("x", encoding="utf-8") as stream:
        json.dump(diagnosis, stream, ensure_ascii=False, indent=2)
    if args.review is not None:
        from .delivery import template

        template(args.plan, args.out, args.review)
    summary = {
        "output": str(args.out.resolve()),
        "report": str((args.out / "index.html").resolve()),
        "diagnosis": str(diagnosis_file.resolve()),
        "review": str(args.review.resolve()) if args.review is not None else None,
        "execution_pass": diagnosis["execution_pass"],
        "design_accepted": False,
    }
    print(json.dumps(summary, indent=2))
    return 0 if diagnosis["execution_pass"] else 2
