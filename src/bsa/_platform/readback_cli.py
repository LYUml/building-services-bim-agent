"""Small CLI surface for model exchange. No SDK discovery during --help."""

import json
from pathlib import Path


def configure(sub):
    from .model_adapters import ADAPTERS

    group = sub.add_parser("readback", help="Inspect, convert and replay saved model evidence")
    actions = group.add_subparsers(dest="readback_command", required=True)
    for action in ("inspect", "convert", "verify"):
        parser = actions.add_parser(action)
        parser.add_argument("source", type=Path)
        parser.add_argument("--adapter", choices=list(ADAPTERS), required=True)
        parser.add_argument("--frame", required=True, help="Caller-confirmed project coordinate frame")
        parser.add_argument("--brief", type=Path, help="Independent supply-air duty schedule")
        parser.add_argument(
            "--blender", type=Path, help="Trusted absolute Blender executable, also settable as BSA_BLENDER"
        )
        if action != "inspect":
            parser.add_argument(
                "--target", choices=[k for k, v in ADAPTERS.items() if v.write], required=action == "convert"
            )
        if action == "verify":
            parser.add_argument("run_dir", type=Path)
        else:
            parser.add_argument("--out", type=Path, required=True)


def dispatch(args):
    from . import model_exchange

    replay = args.readback_command == "verify"
    operation = model_exchange.verify if replay else model_exchange.run
    result = operation(
        args.source,
        args.run_dir if replay else args.out,
        adapter=args.adapter,
        frame=args.frame,
        brief=args.brief,
        target=getattr(args, "target", None),
        blender=args.blender,
    )
    print(json.dumps(result, indent=2))
    return 0
