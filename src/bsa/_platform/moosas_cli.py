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

    setup = actions.add_parser(
        "install-annual", help="Provision the pinned EnergyPlus 26.1 Ubuntu 24.04 build for WSL"
    )
    setup.add_argument("--archive", type=Path, help="Use a local copy of the verified release tarball")
    actions.add_parser("annual-status", help="Inspect the optional EnergyPlus 26.1 files")

    study = actions.add_parser("study", help="Run or replay a single-zone MOOSAS study")
    daylight = actions.add_parser("daylight", help="Audit overcast light levels and compare measured glazing")
    annual_light = actions.add_parser(
        "daylight-year", help="Compare fixed-state annual illuminance and exposure"
    )
    from .result_maps import TARGETS

    for command in (daylight, annual_light):
        command.add_argument(
            "--map-to", nargs="+", choices=TARGETS, help="Export and reopen measured workplane results"
        )
        command.add_argument("--settings", type=Path, required=True, help="Daylight settings JSON")
        command.add_argument("--compare", type=Path, help="An alternative model with the same room and panes")
    daylight.add_argument(
        "--sheet", type=Path, help="Issue or verify A3 daylight plans using a sheet register"
    )
    for command in (study, daylight, annual_light):
        command.add_argument("source", type=Path)
        command.add_argument("--scenario", required=True, type=Path, help="Separate study assumptions JSON")
        command.add_argument("--frame", required=True)
        command.add_argument("--epw", type=Path, help="Explicit local weather for a project_epw scenario")
        command.add_argument("--blender", type=Path)
        destination = command.add_mutually_exclusive_group(required=True)
        destination.add_argument("--out", type=Path, help="Create a new study directory")
        destination.add_argument("--verify", type=Path, help="Independently rerun a saved study")
    study.add_argument(
        "--annual", action="store_true", help="Run and verify the generated IDF with the Ubuntu 26.1 engine"
    )


def dispatch(args):
    if args.moosas_command in ("daylight", "daylight-year"):
        if args.moosas_command == "daylight-year":
            from . import daylight_year as engine

            extra = {}
        else:
            from . import moosas_daylight as engine

            extra = dict(sheet=args.sheet)
        action = engine.verify if args.verify else engine.run
        report = action(
            args.source,
            args.scenario,
            args.settings,
            args.verify or args.out,
            frame=args.frame,
            epw=args.epw,
            blender=args.blender,
            compare=args.compare,
            map_targets=args.map_to,
            **extra,
        )
        print(json.dumps(report, indent=2))
        return 0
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
            annual=args.annual,
        )
        print(json.dumps(report, indent=2))
        return 0
    if args.moosas_command == "install-annual":
        from .ubuntu_energyplus.install import install

        report = install(archive=args.archive)
    elif args.moosas_command == "annual-status":
        from .ubuntu_energyplus import status

        report = status()
    elif args.moosas_command == "install":
        from .moosas_runtime.install import install

        report = install(offline=args.offline)
    else:
        from .moosas_runtime import status

        report = status()
    print(json.dumps(report, indent=2))
    return 0 if report["ready"] else 2
