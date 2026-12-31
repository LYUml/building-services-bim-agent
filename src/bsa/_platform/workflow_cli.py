"""Auditable handoff from a host AI's brief interpretation to engineering tools.

This module does not pretend regex can interpret arbitrary engineering requirements.
The host agent supplies a source-linked plan; execution accepts only known adapters.
"""

import argparse
import json
from pathlib import Path

from .host_runtime import ENGINE_PATHS, parse_provider_options


def execution_arguments(parser, *, workflow=False):
    """Shared by handoff, bsa workflow and python -m bsa.workflow execute."""
    for name in ENGINE_PATHS:
        parser.add_argument("--" + name.replace("_", "-"), type=Path)
    if workflow:
        parser.add_argument("--requirements-result", type=Path)
        parser.add_argument("--fds-release", type=Path)
    parser.add_argument("--module-provider", action="append", default=[], metavar="TASK=PROVIDER")
    parser.add_argument("--disable-module-provider", action="append", default=[])
    parser.add_argument("--moosas-upstream", type=Path)
    parser.add_argument("--moosas-deps", type=Path)


def execution_options(args):
    runtime = {"upstream": args.moosas_upstream, "deps": args.moosas_deps}
    return {
        **{key: getattr(args, key) for key in ENGINE_PATHS if getattr(args, key) is not None},
        "module_providers": parse_provider_options(args.module_provider),
        "disabled_module_providers": args.disable_module_provider,
        "module_runtime": {key: value for key, value in runtime.items() if value is not None},
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    i = sub.add_parser("intake")
    i.add_argument("brief", type=Path)
    i.add_argument("--out", type=Path, required=True)
    i.add_argument("--ocr", type=Path)
    i.add_argument(
        "--supplement",
        type=Path,
        action="append",
        help="Additional brief/rubric under the main brief directory; repeatable",
    )
    v = sub.add_parser("validate")
    v.add_argument("plan", type=Path)
    e = sub.add_parser("execute")
    e.add_argument("plan", type=Path)
    e.add_argument("--out", required=True, type=Path)
    execution_arguments(e, workflow=True)
    e.add_argument("--reuse-checkpoint", type=Path)
    v = sub.add_parser("verify")
    v.add_argument("run_directory", type=Path)
    a = p.parse_args()
    from .engine import ProjectError

    try:
        if a.command == "intake":
            from .workflow_sources import intake

            r = intake(a.brief, a.out, a.ocr, a.supplement)
            print(
                f"Indexed {len(r['passages'])} source passages; coverage: {r['coverage_status']}; interpretation pending"
            )
            if r["coverage_status"] == "blocked":
                return 2
        elif a.command == "validate":
            from .workflow_validation import validate_plan

            validate_plan(a.plan)
            print("Source-linked plan valid; interpretation accuracy still requires review")
        elif a.command == "verify":
            from .workflow_verification import verify

            r = verify(a.run_directory)
            print(json.dumps(r, indent=2))
            if not r["integrity_pass"]:
                return 2
        else:
            from .workflow_execution import execute

            r = execute(
                a.plan,
                a.out,
                requirements_result=a.requirements_result,
                reuse_checkpoint=a.reuse_checkpoint,
                fds_release=a.fds_release,
                **execution_options(a),
            )
            print(json.dumps({"tasks": r["tasks"], "design_accepted": False}, indent=2))
            if not r["execution_pass"]:
                return 2
    except (ProjectError, OSError, ValueError) as exc:
        p.exit(2, str(exc) + "\n")
    return 0
