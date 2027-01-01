"""Thin CLI adapter; SQLite and document engines load only on dispatch."""
from pathlib import Path


def configure(subparsers):
    group = subparsers.add_parser('knowledge', help='Build, verify or query a citable local corpus')
    commands = group.add_subparsers(dest='knowledge_command', required=True)
    from .cases import RIGHTS
    from .case_samples import SAMPLES
    command = commands.add_parser("case-extract", help="Extract an authorized RVT or IFC into a new case folder")
    command.add_argument("model", type=Path)
    command.add_argument("--architecture", type=Path)
    command.add_argument("--project", required=True)
    command.add_argument("--source", required=True)
    command.add_argument("--rights", choices=RIGHTS, required=True)
    command.add_argument("--out", type=Path, required=True)
    command.add_argument("--revit", type=Path)
    command.add_argument("--runner", type=Path)
    command = commands.add_parser("case-sample", help="Download and index one pinned public IFC")
    command.add_argument("key", choices=SAMPLES)
    command.add_argument("--out", type=Path, required=True)
    command = commands.add_parser("case-verify", help="Recheck the source and index hashes")
    command.add_argument("case", type=Path)
    command = commands.add_parser("case-audit", help="Review terminal attribution and case evidence")
    command.add_argument("case", type=Path)
    command = commands.add_parser("case-admit", help="Admit a reopened native air capture after a scoped engineering review")
    command.add_argument("capture", type=Path)
    for key in ("brief", "out"):
        command.add_argument("--" + key, type=Path, required=True)
    for key in ("project", "source"):
        command.add_argument("--" + key, required=True)
    command.add_argument("--rights", choices=RIGHTS, default="local-authorized")
    command = commands.add_parser("case-inspect", help="Inspect rooms, terminals, native sheets or graph evidence")
    command.add_argument("case", type=Path)
    command.add_argument("--section", choices=("rooms","terminals","sheets","members","edges","exceptions"), default="rooms")
    command.add_argument("--uid")
    command.add_argument("--offset", type=int, default=0)
    command.add_argument("--limit", type=int, default=20)
    command = commands.add_parser("case-find", help="Find other projects with similar room use and dimensions")
    command.add_argument("library", type=Path)
    command.add_argument("--target", type=Path, required=True)
    command.add_argument("--room", required=True, help="Target room UID or unambiguous room number")
    command.add_argument("--scope", choices=("rooms","air","supply","reviewed","layout"), default="air")
    command.add_argument("--limit", type=int, default=5)
    command.add_argument("--max-area-ratio", type=float, default=2.0)
    command = commands.add_parser('build')
    command.add_argument('manifest', type=Path)
    command.add_argument('--out', type=Path, required=True)
    command = commands.add_parser('verify')
    command.add_argument('index', type=Path)
    command = commands.add_parser('query')
    command.add_argument('index', type=Path)
    command.add_argument('--text', required=True)
    command.add_argument('--role')
    command.add_argument('--discipline')
    command.add_argument('--jurisdiction')
    command.add_argument('--limit', type=int, default=5)
    command.add_argument('--include-project-facts', action='store_true')
    command.add_argument('--expected-context', type=Path)


def dispatch(args):
    if args.knowledge_command == "case-extract":
        from .cases import extract
        return extract(args.model, args.out, args.project, args.rights, args.source,
                       architecture=args.architecture, revit=args.revit, runner=args.runner)
    if args.knowledge_command == "case-sample":
        from .case_samples import sample
        return sample(args.key, args.out)
    if args.knowledge_command == "case-verify":
        from .cases import verify
        return verify(args.case)
    if args.knowledge_command == "case-audit":
        from .case_quality import audit
        return audit(args.case)
    if args.knowledge_command == "case-admit":
        from .case_admission import admit
        return admit(args.capture, args.brief, args.out, args.project, args.source, args.rights)
    if args.knowledge_command == "case-inspect":
        from .cases import inspect
        return inspect(args.case, section=args.section, uid=args.uid, offset=args.offset, limit=args.limit)
    if args.knowledge_command == "case-find":
        from .case_search import find
        return find(args.library, args.target, args.room, scope=args.scope, limit=args.limit,
                    max_area_ratio=args.max_area_ratio)
    import sqlite3
    from . import index
    try:
        if args.knowledge_command == 'build':
            return index.build(args.manifest, args.out)
        if args.knowledge_command == 'verify':
            return index.verify(args.index)
        return index.query(args.index, args.text, role=args.role, discipline=args.discipline,
            jurisdiction=args.jurisdiction, limit=args.limit,
            include_project_facts=args.include_project_facts, expected_context=args.expected_context)
    except sqlite3.Error as exc:
        raise ValueError('Knowledge lookup engine error: '+str(exc)) from exc
