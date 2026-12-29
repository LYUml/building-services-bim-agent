"""Only the host may install an optional MOOSAS runtime."""

import json
from pathlib import Path


def configure(sub):
    group = sub.add_parser("moosas", help="Use the optional standalone MOOSAS runtime")
    actions = group.add_subparsers(dest="moosas_command", required=True)
    actions.add_parser("status", help="Check the installation and its integrity")
    install = actions.add_parser(
        "install", help="Install the pinned Windows runtime below the BSA host work area"
    )
    install.add_argument(
        "--offline", type=Path, help="Read the pinned archives and distributions from a local folder"
    )

    study = actions.add_parser("study", help="Run or replay a single-zone MOOSAS study")
    study.add_argument("source", type=Path)
    study.add_argument("--scenario", required=True, type=Path, help="Separate study assumptions JSON")
    study.add_argument("--frame", required=True)
    study.add_argument("--epw", type=Path, help="Explicit local weather for a project_epw scenario")
    study.add_argument("--blender", type=Path)
    destination = study.add_mutually_exclusive_group(required=True)
    destination.add_argument("--out", type=Path, help="Create a new study directory")
    destination.add_argument("--verify", type=Path, help="Independently rerun a saved study")


def dispatch(args):
    if args.moosas_command == "study":
        from . import moosas_study

        action = moosas_study.verify if args.verify else moosas_study.run
        report = action(
            args.source,
            args.scenario,
            args.verify or args.out,
            frame=args.frame,
            epw=args.epw,
            blender=args.blender,
        )
        print(json.dumps(report, indent=2))
        return 0
    if args.moosas_command == "install":
        from .moosas_runtime.install import install

        report = install(offline=args.offline)
    else:
        from .moosas_runtime import status

        report = status()
    print(json.dumps(report, indent=2))
    return 0 if report["ready"] else 2
