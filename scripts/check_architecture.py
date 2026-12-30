"""Check BSA import directions and cycles without importing BSA or third-party dependencies."""

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "scripts"))
    from bsa_architecture import budget, reports, sources
    from bsa_architecture.analysis import Analysis
else:
    from scripts.bsa_architecture import budget, reports, sources
    from scripts.bsa_architecture.analysis import Analysis


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--report", type=Path, help="Write Markdown, JSON and DOT reports in the selected directory"
    )
    parser.add_argument("--base", help="Reject any budget increase relative to an earlier Git tree")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--rev", help="Read an immutable Git source revision without touching the checkout")
    group.add_argument(
        "--tighten", action="store_true", help="Remove resolved obligations. Never allow new ones."
    )
    args = parser.parse_args(argv)
    try:
        result = Analysis.read(sources.files(ROOT, args.rev))
        parent = budget.previous(ROOT, args.base) if args.base else None
        if args.tighten:
            print("Retired dependencies:", budget.tighten(result, ROOT))
        limit = budget.parse((ROOT / budget.PATH).read_text(encoding="utf-8"))
        problems = list(budget.check(result, limit, parent=parent))
        print(*reports.overview(result), sep="\n")
        if args.report:
            reports.write(args.report, result, problems)
        for problem in problems[:32]:
            print(problem, file=sys.stderr)
        if len(problems) > 32:
            print(f"{len(problems) - 32} further findings. Use --report for the full list.", file=sys.stderr)
        return int(bool(problems))
    except (KeyError, ValueError, SyntaxError, OSError, subprocess.CalledProcessError) as exc:
        print("Cannot verify architecture:", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
