"""Keep numerical sensitivity distinct from any design recommendation."""

from .metrics import compare, differences, relative


def assess(fields, settings, reference):
    if fields["outside"].sensors[0].area_m2 is not None or len(fields["outside"].sensors) != 1:
        raise ValueError("Expected one reference reading")
    statistics = {k: v.describe(reference) for k, v in fields.items() if k != "outside"}
    outside = fields["outside"].mean
    original, coarse, refined = fields["native"], fields["coarse"], fields["refined"]
    checks = dict(
        native_resampling=compare(original, fields["native_checked"]),
        ray_refinement=compare(coarse, fields["coarse_checked"]),
        spatial_refinement=dict(
            mean_change_lux=refined.mean - fields["coarse_checked"].mean,
            mean_relative_change=relative(fields["coarse_checked"].mean, refined.mean),
        ),
        sample_order=compare(refined, fields["refined_reverse"]),
    )
    violations = []
    for key, record in checks.items():
        for kind in ("mean", "point"):
            metric = ("max_" if kind == "point" else "") + kind + "_relative_change"
            if metric in record and record[metric] > settings["max_" + kind + "_relative_change"]:
                violations.append(f"{key}.{metric}")
    if abs(outside / reference - 1) > 0.005:
        violations.append("outside.relative_error")
    return dict(
        statistics=statistics,
        exterior=dict(
            reference_lux=reference, computed_lux=outside, relative_error=abs(outside / reference - 1)
        ),
        checks=checks,
        violations=violations,
        status="hold" if violations else "within_test_tolerances",
    )


def pair(base, option, baseline_report, option_report):
    """Check direction and separation for measured perturbations only."""
    cases = ("native", "native_checked", "coarse", "coarse_checked", "refined", "refined_reverse")
    stats = {name: compare(base[name], option[name]) for name in cases}
    changes = {key: stats[key]["mean_change_lux"] for key in cases}
    positive = all(v > 0 for v in changes.values())
    negative = all(v < 0 for v in changes.values())

    def spread(fields):
        # Include the effect of both ray settings and discretization on each model.
        values = [fields[k].mean for k in cases if fields[k].area is not None]
        return max(values) - min(values)

    combined = spread(base) + spread(option)
    reasons = []
    if not (positive or negative):
        reasons.append("mean_direction_not_consistent")
    if abs(changes["refined"]) <= combined:
        reasons.append("change_within_combined_observed_spread")
    if baseline_report["violations"]:
        reasons.append("baseline_outside_tolerances")
    if option_report["violations"]:
        reasons.append("alternative_outside_tolerances")
    return dict(
        status="hold" if reasons else "consistent_in_tests",
        reasons=reasons,
        delta_lux=changes,
        direction=None if reasons else ("increased" if positive else "decreased"),
        combined_observed_spread_lux=combined,
        changes=stats,
    )


def local(base, option):
    """Retain the change in both point orders, including sign reversals."""
    a, b = base["refined"], option["refined"]
    first = differences(a, b)
    again = differences(base["refined_reverse"], option["refined_reverse"])
    ra = differences(a, base["refined_reverse"])
    rb = differences(b, option["refined_reverse"])
    for p, x, y, delta, other, da, db in zip(a.sensors, a.lux, b.lux, first, again, ra, rb, strict=True):
        yield p, x, y, delta, other, abs(da) + abs(db)
