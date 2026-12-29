"""Grid differences are observed sensitivity, never a confidence interval."""

from math import isclose

FRACTIONS = ("sda", "ase", "mean_da", "mean_cda", "mean_udi_low", "mean_udi_useful", "mean_udi_high")
CHANGES = (*FRACTIONS, "mean_direct_exceedance_h", "mean_occupied_lux", "mean_occupied_direct_lux")


def delta(a, b):
    if a["occupied_hours"] != b["occupied_hours"] or not isclose(
        a["area_m2"], b["area_m2"], abs_tol=1e-6, rel_tol=0
    ):
        raise ValueError("Comparing annual results requires equal time and area")
    return {k: b[k] - a[k] for k in CHANGES}


def grids(fields, tolerance):
    summary = {k: field.summary for k, field in fields.items()}
    change = delta(summary["coarse"], summary["refined"])
    failures = [f"grid:{k}" for k in FRACTIONS if abs(change[k]) > tolerance]
    return dict(
        grids=summary,
        refined_minus_coarse=change,
        violations=failures,
        status="hold" if failures else "within_test_tolerances",
    )


def pair(a, b, tolerance):
    for name in ("coarse", "refined"):
        if a[name].sensors != b[name].sensors:
            raise ValueError("Annual comparison requires identical sensor cells and order")
    changes = {k: delta(a[k].summary, b[k].summary) for k in a}
    checks = {}
    failures = [
        label + ":" + issue
        for label, case in (("baseline", a), ("alternative", b))
        for issue in grids(case, tolerance)["violations"]
    ]
    for name in FRACTIONS:
        coarse, refined = (changes[k][name] for k in ("coarse", "refined"))
        spread = abs(refined - coarse)
        same_direction = coarse * refined > 0
        above = abs(refined) > spread
        checks[name] = dict(
            absolute_difference=spread, same_direction=same_direction, refined_change_exceeds_difference=above
        )
        if spread > tolerance:
            failures.append("change_grid:" + name)
        if (coarse or refined) and (not same_direction or not above):
            failures.append("sensitive:" + name)
    return dict(
        alternative_minus_baseline=changes,
        checks=checks,
        violations=failures,
        status="hold" if failures else "consistent_in_tests",
    )
