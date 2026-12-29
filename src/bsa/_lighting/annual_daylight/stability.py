"""Compare independent sampling profiles without conflating area and location."""

from math import fsum

from .comparison import FRACTIONS, delta


def _changed(a, b, key):
    cells = [p for p, x, y in zip(a.sensors, a.points, b.points, strict=True) if x[key] != y[key]]
    area = fsum(p.area_m2 for p in cells)
    return dict(points=len(cells), area_m2=area, area_fraction=area / a.summary["area_m2"])


def repeat(a, b, tolerance):
    if a.sensors != b.sensors:
        raise ValueError("Sampling profiles must use identical sensor cells and order")
    values = delta(a.summary, b.summary)
    changes = {key: _changed(a, b, key) for key in ("meets_da", "exceeds_duration")}
    failures = [k for k in FRACTIONS if abs(values[k]) > tolerance]
    failures.extend(k for k, v in changes.items() if v["area_fraction"] > tolerance)
    return dict(check_minus_primary=values, class_changes=changes, violations=failures)


def effect(a, b, check_a, check_b, tolerance):
    """Estimate sensitivity of the alternative-minus-baseline difference at a fixed grid."""
    rows = {}
    failures = []
    before = delta(a.summary, b.summary)
    after = delta(check_a.summary, check_b.summary)
    for k in FRACTIONS:
        x, y = before[k], after[k]
        spread = abs(y - x)
        if spread > tolerance or ((x or y) and (x * y <= 0 or abs(y) <= spread)):
            failures.append(k)
        rows[k] = dict(primary=x, check=y, absolute_difference=spread)
    return dict(effects=rows, violations=failures)


def review(primary, check, tolerance):
    if primary.keys() != check.keys():
        raise ValueError("Both sampling profiles must cover the same design options")
    cases = {}
    failures = []
    paired = {}
    for label, fields in primary.items():
        cases[label] = {}
        for key in ("coarse", "refined"):
            row = repeat(fields[key], check[label][key], tolerance)
            cases[label][key] = row
            failures.extend(f"{label}:{key}:{k}" for k in row["violations"])
    if "alternative" in cases:
        for key in ("coarse", "refined"):
            row = effect(
                primary["baseline"][key],
                primary["alternative"][key],
                check["baseline"][key],
                check["alternative"][key],
                tolerance,
            )
            paired[key] = row
            failures.extend(f"comparison:{key}:{k}" for k in row["violations"])
    return dict(
        models=cases,
        comparison=paired,
        violations=failures,
        status="hold" if failures else "consistent_in_tests",
    )
