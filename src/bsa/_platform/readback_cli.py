"""Small CLI surface for model exchange. No SDK discovery during --help."""

import json
from pathlib import Path


def configure(sub):
    from .model_adapters import ADAPTERS, TARGETS

    conversion = sub.add_parser(
        "convert", help="Convert a model to one or more formats and verify saved outputs"
    )
    conversion.add_argument("source", type=Path)
    conversion.add_argument(
        "--from", dest="adapter", choices=list(ADAPTERS), help="Override input extension detection"
    )
    conversion.add_argument("--to", dest="targets", nargs="+", choices=TARGETS, required=True)
    conversion.add_argument("--frame", required=True, help="Caller-confirmed project coordinate frame")
    conversion.add_argument("--context", type=Path, help="Optional bound floor context JSON")
    conversion.add_argument("--brief", type=Path, help="Independent supply-air duty schedule")
    conversion.add_argument("--blender", type=Path, help="Trusted absolute Blender executable")
    output = conversion.add_mutually_exclusive_group(required=True)
    output.add_argument("--out", type=Path, help="Fresh project folder")
    output.add_argument("--verify", type=Path, help="Existing output folder to replay without writing")

    group = sub.add_parser("readback", help="Inspect, convert and replay saved model evidence")
    actions = group.add_subparsers(dest="readback_command", required=True)
    _dwelling(actions, TARGETS)
    catalogue = actions.add_parser("formats", help="List model formats and check installed dependencies")
    catalogue.add_argument("--blender", type=Path)
    for action in ("inspect", "convert", "verify", "plan", "verify-plan"):
        parser = actions.add_parser(action)
        parser.add_argument("source", type=Path)
        parser.add_argument("--adapter", choices=list(ADAPTERS), required=True)
        parser.add_argument("--frame", required=True, help="Caller-confirmed project coordinate frame")
        parser.add_argument("--context", type=Path, help="Optional bound floor context JSON")
        parser.add_argument("--brief", type=Path, help="Independent supply-air duty schedule")
        if action in ("plan", "verify-plan"):
            parser.add_argument(
                "--schedules",
                action="store_true",
                help="Include paged A3 schedules, a drawing set and analysis tables",
            )
            parser.add_argument(
                "--details",
                action="store_true",
                help="Include schedules and indexed duct layout details at model coordinates",
            )
            parser.add_argument("--sheet", type=Path, help="Optional project drawing register")
        parser.add_argument(
            "--blender", type=Path, help="Trusted absolute Blender executable, also settable as BSA_BLENDER"
        )
        if action in ("convert", "verify"):
            parser.add_argument("--target", choices=TARGETS, required=action == "convert")
        if action in ("verify", "verify-plan"):
            parser.add_argument("run_dir", type=Path)
        else:
            parser.add_argument("--out", type=Path, required=True)


def _dwelling(actions, targets):
    from .model_adapters import ENGINEERING_TARGETS

    cmd = actions.add_parser(
        "dwelling", help="Replay one room-air candidate and issue checked floor models and A3 drawings"
    )
    cmd.add_argument("candidate", type=Path, help="Sealed bsa.roomair-inputs/1 candidate directory")
    cmd.add_argument(
        "--config", type=Path, required=True, help="Original room-air optimization configuration"
    )
    cmd.add_argument("--model", type=Path, required=True, help="Normalized residential survey JSON")
    cmd.add_argument("--epw", type=Path, required=True, help="Original weather file")
    cmd.add_argument(
        "--energyplus", type=Path, required=True, help="Trusted absolute host EnergyPlus executable"
    )
    cmd.add_argument("--to", dest="targets", choices=targets, nargs="+", required=True)
    cmd.add_argument(
        "--draw-from",
        choices=ENGINEERING_TARGETS,
        help="Selected engineering output, default first native engineering target",
    )
    cmd.add_argument("--blender", type=Path, help="Trusted absolute Blender executable")
    cmd.add_argument("--date", help="Optional drawing register date YYYY-MM-DD")
    cmd.add_argument("--book", action="store_true", help="Include linked equipment, installation and section sheets")
    output = cmd.add_mutually_exclusive_group(required=True)
    output.add_argument("--out", type=Path, help="New project delivery directory")
    output.add_argument(
        "--verify", type=Path, help="Regenerate checks without modifying this existing delivery"
    )


def dispatch(args):
    if args.command == "convert":
        from . import model_conversion

        operation = model_conversion.verify if args.verify else model_conversion.run
        result = operation(
            args.source,
            args.verify or args.out,
            adapter=args.adapter,
            targets=args.targets,
            frame=args.frame,
            brief=args.brief,
            context=args.context,
            blender=args.blender,
        )
        print(json.dumps(result, indent=2))
        return 0 if result["complete"] else 2
    if args.readback_command == "dwelling":
        from . import dwelling_delivery

        operation = dwelling_delivery.verify if args.verify else dwelling_delivery.run
        result = operation(
            args.candidate,
            args.verify or args.out,
            config=args.config,
            model=args.model,
            epw=args.epw,
            energyplus=args.energyplus,
            targets=args.targets,
            draw_from=args.draw_from,
            book=args.book,
            date=args.date,
            blender=args.blender,
        )
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0
    if args.readback_command == "formats":
        from .model_adapters.catalogue import formats

        print(json.dumps(formats(blender=args.blender), indent=2))
        return 0
    from . import model_exchange, plan_review

    plan = args.readback_command in ("plan", "verify-plan")
    module = plan_review if plan else model_exchange
    replay = args.readback_command in ("verify", "verify-plan")
    operation = module.verify if replay else module.run
    result = operation(
        args.source,
        args.run_dir if replay else args.out,
        adapter=args.adapter,
        frame=args.frame,
        brief=args.brief,
        context=args.context,
        blender=args.blender,
        **(
            {"sheet": args.sheet, "schedules": args.schedules, "details": args.details}
            if plan
            else {"target": getattr(args, "target", None)}
        ),
    )
    print(json.dumps(result, indent=2))
    return 0
