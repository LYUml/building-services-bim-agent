"""Auditable handoff from a host AI's brief interpretation to engineering tools.

This module does not pretend regex can interpret arbitrary engineering requirements.
The host agent supplies a source-linked plan; execution accepts only known adapters.
"""

import argparse
import json
from pathlib import Path

from .engine import ProjectError
from .workflow_execution import execute
from .workflow_sources import intake
from .workflow_validation import validate_plan
from .workflow_verification import verify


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
    e.add_argument("--energyplus", type=Path)
    e.add_argument("--autocad", type=Path)
    e.add_argument("--radiance-bin", type=Path)
    e.add_argument("--ifcmcp-python", type=Path)
    e.add_argument("--pdf2plot-python", type=Path)
    e.add_argument("--honeybee-python", type=Path)
    e.add_argument("--fds-release", type=Path)
    e.add_argument("--three-phase-python", type=Path)
    e.add_argument("--graphviz", type=Path)
    e.add_argument("--requirements-result", type=Path)
    e.add_argument("--reuse-checkpoint", type=Path)
    e.add_argument("--module-provider", action="append", default=[], metavar="TASK=PROVIDER")
    e.add_argument("--disable-module-provider", action="append", default=[])
    e.add_argument("--moosas-upstream", type=Path)
    e.add_argument("--moosas-deps", type=Path)
    v = sub.add_parser("verify")
    v.add_argument("run_directory", type=Path)
    a = p.parse_args()
    try:
        if a.command == "intake":
            r = intake(a.brief, a.out, a.ocr, a.supplement)
            print(
                f"Indexed {len(r['passages'])} source passages; coverage: {r['coverage_status']}; interpretation pending"
            )
            if r["coverage_status"] == "blocked":
                return 2
        elif a.command == "validate":
            validate_plan(a.plan)
            print("Source-linked plan valid; interpretation accuracy still requires review")
        elif a.command == "verify":
            r = verify(a.run_directory)
            print(json.dumps(r, indent=2))
            if not r["integrity_pass"]:
                return 2
        else:
            overrides = {}
            for item in a.module_provider:
                task, sep, provider = item.partition("=")
                if not sep or not task or not provider or task in overrides:
                    raise ProjectError("Unique TASK=PROVIDER module overrides required")
                overrides[task] = provider
            r = execute(
                a.plan,
                a.out,
                a.energyplus,
                a.autocad,
                a.radiance_bin,
                a.ifcmcp_python,
                a.three_phase_python,
                a.graphviz,
                a.pdf2plot_python,
                a.honeybee_python,
                module_providers=overrides,
                module_runtime=dict(upstream=a.moosas_upstream, deps=a.moosas_deps),
                disabled_module_providers=a.disable_module_provider,
                requirements_result=a.requirements_result,
                reuse_checkpoint=a.reuse_checkpoint,
                fds_release=a.fds_release,
            )
            print(json.dumps({"tasks": r["tasks"], "design_accepted": False}, indent=2))
            if not r["execution_pass"]:
                return 2
    except (ProjectError, OSError, ValueError) as exc:
        p.exit(2, str(exc) + "\n")
    return 0
