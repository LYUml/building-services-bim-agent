"""A finite set of specific surviving dependencies. A budget can only shrink."""

import json
import subprocess
from collections import defaultdict
from pathlib import Path

from . import air, foundation, solver, sources
from .analysis import Analysis

PATH = Path("locks/architecture.json")
FORMAT = "bsa.architecture/1"


def serialize(debt):
    by_rule = defaultdict(lambda: defaultdict(list))
    for rule, source, target in sorted(debt):
        by_rule[rule][source].append(target)
    # Keep one source per line so parallel domain removals are easy to review.
    groups = []
    for rule, members in sorted(by_rule.items()):
        rows = [f"      {json.dumps(k)}: {json.dumps(v)}" for k, v in members.items()]
        groups.append(f'    "{rule}": {{\n' + ",\n".join(rows) + "\n    }")
    return '{\n  "schema": "' + FORMAT + '",\n  "remaining": {\n' + ",\n".join(groups) + "\n  }\n}\n"


def parse(text):
    data = json.loads(text)
    if not isinstance(data, dict) or data.get("schema") != FORMAT:
        raise ValueError("Wrong dependency budget format")
    result = {
        (rule, source, target)
        for rule, group in data["remaining"].items()
        for source, targets in group.items()
        for target in targets
    }
    if text.replace("\r\n", "\n") != serialize(result):
        raise ValueError("Noncanonical or duplicate dependency budget. Use the checked-in format.")
    return result


def previous(root, revision):
    """On first introduction also compare to the actual parent source, not an empty list."""
    commit = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", revision + "^{commit}"], text=True, cwd=root
    ).strip()
    exists = subprocess.check_output(["git", "ls-tree", commit, "--", PATH.as_posix()], cwd=root)
    if exists:
        return parse(
            subprocess.check_output(
                ["git", "show", commit + ":" + PATH.as_posix()], cwd=root, text=True, encoding="utf-8"
            )
        )
    return set(Analysis.read(sources.files(root, commit)).debt)


def check(result, budget, *, parent=None, exact=True):
    """A deleted edge cannot pay for another edge or a new participant in an SCC."""
    yield from solver.violations(result)
    for component in (*foundation.COMPONENTS, *air.COMPONENTS):
        yield from component.violations(result)
    for row in result.imports:
        if row.origin == "unresolved":
            yield f"{row.location(result.modules)}: unresolved internal import {row.target}"
    if parent is not None:
        for key in sorted(budget - parent):
            yield "Budget expansion rejected: " + " ".join(key)
    # Moving one closing edge into a function makes the import-time SCC vanish.
    # The dependency still exists and is part of the same runtime cycle.
    for rule, source, target in sorted(budget | (parent or set())):
        if (
            rule == "load"
            and (source, target) not in result.graphs["load"]
            and ("runtime", source, target) in result.debt
        ):
            yield "Moving a cycle to local imports is not a repair.\n" + result.describe(
                "runtime", source, target
            )
    # File-level cycles are retired. Even an edited lock in a source archive
    # without a Git parent must not authorize a new one.
    for key in sorted(result.debt):
        if key[0] in {"load", "runtime"} or key not in budget:
            yield result.describe(*key)
    if exact and budget - result.debt.keys():
        yield (
            f"Retire {len(budget - result.debt.keys())} resolved dependencies with "
            "python scripts/check_architecture.py --tighten"
        )


def tighten(result, root):
    path = root / PATH
    existing = parse(path.read_text(encoding="utf-8"))
    issues = list(check(result, existing, exact=False))
    if issues:
        raise ValueError("Cannot widen the architecture budget.\n" + "\n".join(issues))
    if existing != set(result.debt):
        path.write_text(serialize(result.debt), encoding="utf-8", newline="\n")
    return len(existing) - len(result.debt)
