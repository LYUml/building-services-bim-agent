"""Classify occupied comfort failures and preserve the coincident operating state."""

import numpy as np


def analyse(awake, pmv, ppd, t, mrt, rh, hot, cool, s):
    valid = awake & np.isfinite(pmv) & np.isfinite(ppd)
    passed = valid & (abs(pmv) <= s["pmv_limit"]) & (ppd <= s["ppd_limit"])
    outside = valid & ~passed
    cold = outside & (pmv < 0)
    warm = outside & (pmv > 0)
    if not np.array_equal(cold | warm, outside):
        raise ValueError("Unresolved neutral failure. Check PMV and PPD targets")
    required = int(np.ceil(s["comfort_fraction"] * int(awake.sum())))
    missing = int((awake & ~valid).sum())
    worst = None
    if outside.any():
        i = int(np.argmax(np.where(outside, ppd, -1)))
        worst = dict(
            hour_ending=i + 1,
            air_c=float(t[i]),
            radiant_c=float(mrt[i]),
            rh_pct=float(rh[i]),
            pmv=float(pmv[i]),
            ppd_pct=float(ppd[i]),
        )

    def count(mask):
        return int((mask & outside).sum())

    return dict(
        cold_h=int(cold.sum()),
        warm_h=int(warm.sum()),
        unknown_h=missing,
        required_h=required,
        shortfall_h=max(0, required - int(passed.sum())),
        heating_h=count(hot > 0),
        cooling_h=count(cool > 0),
        cycling_both_h=count((hot > 0) & (cool > 0)),
        inactive_h=count((hot <= 0) & (cool <= 0)),
        dry_h=count(rh < 30),
        humid_h=count(rh > 70),
        colder_surfaces_h=int((cold & (mrt < t)).sum()),
        worst=worst,
    )


def detail(q):
    return f"{q['cold_h']} cold, {q['warm_h']} warm and {q['unknown_h']} unavailable occupied hours."


def records(perf):
    for label, mode in (("P", "base"), ("R", "near_rating")):
        if not perf.get(mode):
            continue
        case = perf[mode]
        for k in sorted(case["zones"]):
            z = case["zones"][k]
            for test in ("comfort", "sensitivity"):
                stats = z[test]
                q = case["comfort_hours"][k][test]
                if stats["status"] != "pass" or not z["unmet_pass"]:
                    yield label, k, stats, q


def fields(item):
    label, k, stats, q = item
    return [
        label + " / " + k,
        f"{stats['vr_ms']:g}",
        str(stats["inside_hours"]),
        *[
            str(q[f + "_h"])
            for f in (
                "cold",
                "warm",
                "unknown",
                "shortfall",
                "heating",
                "cooling",
                "dry",
                "colder_surfaces",
            )
        ],
    ]


def worst_line(item):
    label, k, stats, q = item
    head = f"{label} / {k}    {stats['vr_ms']:g} m/s"
    v = q["worst"]
    if not v:
        return head + "    No valid out-of-band PMV hour"
    return (
        head
        + f"    Hour {v['hour_ending']}    Air {v['air_c']:.1f} C    Radiant {v['radiant_c']:.1f} C"
        + f"    RH {v['rh_pct']:.1f}%    PMV {v['pmv']:+.2f}    PPD {v['ppd_pct']:.1f}%"
    )


TITLE = "Occupied comfort review"


def pages(perf, page, row, txt, ink, rust):
    issues = list(records(perf))
    for start in range(0, len(issues), 6):
        chunk = issues[start : start + 6]
        page(
            TITLE,
            "P is the primary case. R is the near-rating sensitivity. Hours use both PMV and PPD limits. Speed is an assumed occupied-zone value.",
        )
        cols = [40, 139, 207, 271, 333, 397, 473, 535, 598, 659, 719]
        row(
            129,
            cols,
            [
                "Room",
                "m/s",
                "Pass",
                "Cold",
                "Warm",
                "Missing",
                "Gap",
                "Heat",
                "Cool",
                "Dry",
                "Cold MRT",
            ],
            True,
        )
        for i, item in enumerate(chunk):
            row(153 + i * 18, cols, fields(item))
        txt(
            37,
            283,
            "Worst valid hour by predicted percentage dissatisfied",
            12,
            ink,
            True,
        )
        for i, item in enumerate(chunk):
            txt(40, 308 + i * 18, worst_line(item), 10)
        for i, line in enumerate(
            [
                "Gap is the additional passing time needed. Missing hours stay in the denominator. Cold and warm use the sign of PMV at failed hours.",
                "Heat and cool count failed hours with thermal output. Both can occur in one hour. Dry counts failed hours under 30% RH for diagnosis only.",
                "Cold MRT counts cold failures with mean radiant temperature below room air temperature. Coincidence does not establish the cause.",
                "Check the envelope, control sequence, moisture and air movement before changing equipment. Hour numbers start at 1 on 1 January.",
            ]
        ):
            txt(38, 443 + i * 23, line, 10, rust if i == 3 else ink, i == 3)


def verify_report(text, perf):
    body = " ".join(text.split())
    issues = list(records(perf))
    if body.count(TITLE) != (len(issues) + 5) // 6:
        raise ValueError("Comfort review page count")
    for item in issues:
        for line in (" ".join(fields(item)), worst_line(item)):
            if " ".join(line.split()) not in body:
                raise ValueError("Stale comfort hour evidence " + item[1])
