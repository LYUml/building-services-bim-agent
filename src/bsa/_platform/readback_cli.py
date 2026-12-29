"""Small CLI surface for model exchange. No SDK discovery during --help."""

import json
from pathlib import Path


def configure(sub):
    from .model_adapters import ADAPTERS

    group = sub.add_parser("readback", help="Inspect, convert and replay saved model evidence")
    actions = group.add_subparsers(dest="readback_command", required=True)
    for action in ("inspect", "convert", "verify", "plan", "verify-plan"):
        parser = actions.add_parser(action)
        parser.add_argument("source", type=Path)
        parser.add_argument("--adapter", choices=list(ADAPTERS), required=True)
        parser.add_argument("--frame", required=True, help="Caller-confirmed project coordinate frame")
        parser.add_argument("--brief", type=Path, help="Independent supply-air duty schedule")
        if action in ("plan", "verify-plan"):
            parser.add_argument("--sheet", type=Path, help="Optional project drawing register")
        parser.add_argument(
            "--blender", type=Path, help="Trusted absolute Blender executable, also settable as BSA_BLENDER"
        )
        if action in ("convert", "verify"):
            parser.add_argument(
                "--target", choices=[k for k, v in ADAPTERS.items() if v.write], required=action == "convert"
            )
        if action in ("verify", "verify-plan"):
            parser.add_argument("run_dir", type=Path)
        else:
            parser.add_argument("--out", type=Path, required=True)


def dispatch(args):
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
        blender=args.blender,
        **({"sheet": args.sheet} if plan else {"target": getattr(args, "target", None)}),
    )
    print(json.dumps(result, indent=2))
    return 0
