"""Host entry point. A study never chooses an executable."""

import json
from pathlib import Path


def building(args):
    from . import building_design_workflow as study

    action = study.verify if args.verify else study.run
    report = action(args.model, args.verify or args.out, brief=args.brief, air_study=args.air_study,
                    profile=args.profile, prepare_only=args.prepare_only,
                    air=args.air, annual=args.annual, epw=args.epw, energyplus=args.energyplus,
                    optics=args.optics, ies=args.ies, radiance_bin=args.radiance_bin, workers=args.workers)
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0 if args.prepare_only or report["selected_id"] or args.verify else 2


def configure(sub):
    joint = sub.add_parser("optimize-building", help="Choose compatible air, lighting, water and power systems")
    joint.add_argument("model", type=Path, help="Source IFC with measured room solids")
    basis = joint.add_mutually_exclusive_group(required=True)
    basis.add_argument("--brief", type=Path, help="Supply duties, prices and decision priorities")
    basis.add_argument("--profile", choices=["office"], help="Prepare study assumptions from measured IFC rooms")
    joint.add_argument("--prepare-only", action="store_true",
                       help="Export profile inputs or check fixed connection boxes with --brief and --air only")
    source = joint.add_mutually_exclusive_group()
    source.add_argument("--air-study", type=Path, help="Reuse all eligible designs of a recorded annual study")
    source.add_argument("--air", type=Path, help="Run an annual distribution problem first")
    for name in ("annual", "epw", "energyplus", "optics", "ies", "radiance-bin"):
        joint.add_argument("--" + name, type=Path)
    joint.add_argument("--workers", type=int, default=1, help="1 to 8 processes for new annual trials")
    out = joint.add_mutually_exclusive_group(required=True)
    out.add_argument("--out", type=Path, help="New integrated study directory")
    out.add_argument("--verify", type=Path, help="Replay the study and reopen its IFCs")
    joint.set_defaults(project_handler=building)

    decision = sub.add_parser("reselect", help="Apply new priorities to admissible trials of a saved study")
    decision.add_argument("run_dir", type=Path)
    decision.add_argument("preferences", type=Path, nargs="?", help="Decision JSON, defaults to existing priorities")
    decision.add_argument("--also", type=Path, nargs="+", metavar="DECISION",
                          help="Compare additional independent decisions using the same checked inventory")
    decision.add_argument("--benchmark-budget", type=int,
                          help="Measure this many adaptive trials against a fully evaluated catalogue")
    decision.add_argument("--indoor-height-model", type=Path, metavar="SURVEY",
                          help="Check the product-specific mounting limits using the original roomair survey")
    decision.add_argument("--alternative-roomair", type=Path, metavar="OTHER_STUDY",
                          help="Pool matched FDXM and AC026 catalogues with both mounting checks")
    decision.add_argument("--compare-to", metavar="CANDIDATE",
                          help="Explain metric changes from an observed ID using every order of the changed choices")
    decision.set_defaults(project_handler=reselect)
    cmd = sub.add_parser("optimize", help="Search or replay a constrained building design study")
    cmd.add_argument("problem", type=Path)
    cmd.add_argument("--model", type=Path, help="Routing site building, supply tree, bound thermal model or roomair building")
    cmd.add_argument("--annual", type=Path, help="Annual design catalogue JSON")
    cmd.add_argument("--epw", type=Path, help="Annual weather input")
    cmd.add_argument("--energyplus", type=Path, help="Host EnergyPlus executable for annual studies")
    cmd.add_argument("--optics", type=Path, help="Replace template LPD with checked fixture layouts")
    cmd.add_argument("--ies", type=Path, help="Supply the fixture photometry for --optics")
    cmd.add_argument("--radiance-bin", type=Path, help="Host Radiance binaries for --optics")
    cmd.add_argument("--workers", type=int, default=1, help="1 to 8 processes for exact or factored trials")
    target = cmd.add_mutually_exclusive_group(required=True)
    target.add_argument("--out", type=Path, help="New directory for candidate evidence")
    target.add_argument("--verify", type=Path, help="Recompute every candidate of a saved study")


def reselect(args):
    from .optimization import decision

    try:
        report = decision.reselect(args.run_dir, args.preferences, benchmark_budget=args.benchmark_budget,
                                   indoor_height_model=args.indoor_height_model,
                                   alternative_roomair=args.alternative_roomair, also=args.also,
                                   compare_to=args.compare_to)
    except (TypeError, KeyError) as exc:
        raise ValueError(f"Invalid optimization data: {exc}") from exc
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0 if report["selected_id"] else 2


def dispatch(args):
    from . import design_search_workflow as study

    action = study.verify if args.verify else study.run
    report = action(args.problem, args.verify or args.out, model=args.model,
                    annual=args.annual, epw=args.epw, energyplus=args.energyplus,
                    optics=args.optics, ies=args.ies, radiance_bin=args.radiance_bin, workers=args.workers)
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0 if report["selected_id"] or args.verify else 2
