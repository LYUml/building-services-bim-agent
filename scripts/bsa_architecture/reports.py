"""Portable text, DOT and JSON views. Reports contain no absolute paths or source code."""

import json
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path

from . import directions, graph


def overview(result):
    meta = result.summary()
    lines = [
        f"{meta['files']} files including the package root. "
        f"{meta['internal'].get('top', 0)} loading, {meta['internal'].get('local', 0)} delayed "
        f"and {meta['internal'].get('type', 0)} type-only internal references."
    ]
    for k, v in meta["graphs"].items():
        lines.append(
            f"{k}: {v['edges']} edges, {v['groups']} cycles (SCCs), "
            f"{v['members']} members, largest {v['largest']}"
        )
    classes = Counter()
    for k, _, _ in result.debt:
        classes[k.partition("/")[0]] += 1
    lines.append("Guarded edges by check: " + ", ".join(f"{k}={v}" for k, v in sorted(classes.items())))
    return lines


def examples(result):
    """One short edge witness per group, with actual file and line evidence."""
    for name, groups in result.groups.items():
        edges = result.graphs[name]
        adj = graph.adjacent(edges)
        for members in groups:
            first = members[0]
            second = next(n for n in adj[first] if n in members)
            yield name, members, result.describe(name, first, second)


def markdown(result, errors):
    lines = [
        "# BSA architecture",
        "",
        "## Explicit imports",
        "",
        *("- " + line for line in overview(result)),
        "",
        "Groups are strongly connected components. A package represents one public name under `bsa`.",
        "Locations identify explicit imports. A static cycle does not prove a runtime failure.",
        "Import-time and runtime groups exclude typing guards. Calls with computed targets require manual review.",
        "",
        "## Gate",
        "",
    ]
    lines += (
        ["```", *errors[:20], "```"] if errors else ["No new violations. All recorded obligations match."]
    )
    lines.extend(["", "## Layer directions", "", "| Importer | May import |", "| --- | --- |"])
    for role, targets in directions.ALLOWED.items():
        lines.append(f"| {role} | {', '.join(sorted(targets))} |")
    lines += [
        "",
        "## Dynamic dispatch",
        "",
        "Computed calls are inventoried without guessing their targets.",
        "",
    ]
    for i in result.imports:
        if i.origin == "computed":
            lines.append(f"- `{i.location(result.modules)}` via `{i.target}`")
    lines += ["", "## Cycle witnesses", ""]
    for name, members, witness in examples(result):
        lines += [f"### {name} / {members[0]} ({len(members)} members)", "", "```", witness, "```", ""]
    return "\n".join(lines)


def _dot(result, level):
    """A graph of cyclic components, or the complete domain-to-domain fan-out."""
    lines = ["digraph bsa {", "  rankdir=LR;", '  node [shape=box,fontname="Arial"];']
    if level == "domain":
        groups = graph.collect(result.modules, result.imports, by="domain")
    else:
        groups = graph.cyclic(result.graphs[level])
    for (a, b), rows in groups.items():
        style = "solid" if any(r.kind == "top" for r in rows) else "dashed"
        files = len({(r.source, r.target) for r in rows})
        lines.append(f'  "{a}" -> "{b}" [style={style},label="{files}"];')
    return "\n".join([*lines, "}", ""])


def inventory(result):
    modules = {
        name: dict(path=m.path, role=directions.role(m), domain=m.domain, group=m.group)
        for name, m in sorted(result.modules.items())
    }
    checks = defaultdict(list)
    for (rule, _, _), rows in result.debt.items():
        for item in rows:
            checks[item].append(rule)
    rows = [dict(**asdict(i), checks=checks[i]) for i in sorted(result.imports)]
    return dict(
        schema="bsa.imports/1",
        modules=modules,
        imports=rows,
        cycles=result.groups,
        allowed={k: sorted(v) for k, v in directions.ALLOWED.items()},
    )


def write(out: Path, result, errors):
    out.mkdir(parents=True, exist_ok=True)
    snapshot = inventory(result)
    template = Path(__file__).with_name("viewer.html").read_text(encoding="utf-8")
    payload = json.dumps(snapshot, separators=(",", ":")).replace("<", "\\u003c")
    (out / "index.html").write_text(template.replace("__SNAPSHOT__", payload), encoding="utf-8", newline="\n")
    for name, data in (("summary", dict(**result.summary(), errors=errors)), ("imports", snapshot)):
        (out / f"{name}.json").write_text(
            json.dumps(data, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
    for key in ["domain", *result.graphs]:
        (out / f"{key}.dot").write_text(_dot(result, key), encoding="utf-8", newline="\n")
    (out / "summary.md").write_text(markdown(result, errors), encoding="utf-8", newline="\n")
