"""Match regenerated family ends to the issued service graph before creating runs.

Executed inside IronPython as well as by the offline regression tests. All points
are in metres in the Revit internal frame, including on rotated sites.
"""

import math


def _gap_mm(a, b):
    if len(a) != 3 or len(b) != 3:
        raise ValueError("Expected a three-dimensional port or insertion point")
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3))) * 1000


def check_placement(job, observed):
    """A planned end must identify exactly one host port and vice versa."""
    expected = {key: [] for key in job["nodes"]}
    # Preserve the duct and pipe creation checks (0.0001 and 0.0002 feet).
    for collection, size, limit in (
        ("ducts", "mm", 0.03048),
        ("pipes", "nominal_mm", 0.06096),
    ):
        for run, line in sorted(job[collection].items()):
            for side, point in (("a", "start"), ("b", "end")):
                expected[line[side]].append(
                    (run, side, collection, line[point], line[size], limit)
                )
    if set(observed) != set(expected):
        raise ValueError("Instance inventory changed before service routing")
    issues = []
    matched = []
    for key, planned in sorted(expected.items()):
        actual = observed[key]
        offset = _gap_mm(job["nodes"][key]["xyz"], actual["xyz"])
        if not offset <= 0.03048:
            issues.append(dict(mark=key, issue="insertion", gap_mm=offset))
        ends = actual["ends"]
        used = set()
        for run, side, kind, point, diameter, limit in planned:
            record = dict(mark=key, run=run, side=side)
            distances = [
                (_gap_mm(point, port["xyz"]), i)
                for i, port in enumerate(ends)
                if port["kind"] == kind
            ]
            candidates = [(gap, i) for gap, i in distances if gap <= limit]
            if len(candidates) != 1:
                record.update(
                    issue="ambiguous" if candidates else "missing",
                    target_m=point,
                    nearest_mm=min(distances)[0] if distances else None,
                )
                issues.append(record)
                continue
            gap, i = candidates[0]
            port = ends[i]
            record.update(port=port["id"], gap_mm=gap, diameter_mm=port["mm"])
            if i in used:
                issues.append(dict(record, issue="reused"))
            elif not abs(diameter - port["mm"]) <= 0.01:
                issues.append(dict(record, issue="diameter", expected_mm=diameter))
            else:
                matched.append(record)
            used.add(i)
        for i, port in enumerate(ends):
            if i not in used:
                issues.append(dict(mark=key, issue="unassigned", port=port["id"]))
    return dict(
        instances=len(expected),
        planned=sum(len(items) for items in expected.values()),
        matched=matched,
        issues=issues,
    )
