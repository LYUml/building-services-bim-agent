"""DataDrivenConstruction clash-resolution-analyzer code excerpts, MIT. See upstream.json."""

from collections import defaultdict


def summarize(issues):
    matrix = defaultdict(lambda: defaultdict(int))
    disciplines = defaultdict(list)
    patterns = []
    for finding in issues:
        d1, d2 = finding["disciplines"]
        matrix[d1][d2] += 1
        if d1 != d2:
            matrix[d2][d1] += 1
        disciplines[tuple(sorted((d1, d2)))].append(finding)
    for pair, rows in sorted(disciplines.items()):
        if len(rows) < 3:
            continue
        systems = defaultdict(list)
        for finding in rows:
            key = tuple(sorted(finding["systems"]))
            systems[key].append(finding)
        for syspair, group in sorted(systems.items()):
            if len(group) >= 2:
                patterns.append(
                    dict(
                        disciplines=list(pair),
                        systems=list(syspair),
                        count=len(group),
                        issues=sorted(i["key"] for i in group),
                    )
                )
    return dict(matrix={k: dict(v) for k, v in matrix.items()}, patterns=patterns)
