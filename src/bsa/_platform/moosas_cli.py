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


def dispatch(args):
    if args.moosas_command == "install":
        from .moosas_runtime.install import install

        report = install(offline=args.offline)
    else:
        from .moosas_runtime import status

        report = status()
    print(json.dumps(report, indent=2))
    return 0 if report["ready"] else 2
