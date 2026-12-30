"""Independent pairwise review of plan and elevation gaps in metres."""

from math import hypot

from bsa.readback.air_envelopes import TOL


def measure(moving, fixed, required):
    for key, a in sorted(moving.items()):
        for mark, b in sorted(fixed.items()):
            xy = a.footprint.distance(b.footprint)
            overlap = a.overlap(b)
            dz = max(0.0, -overlap)
            gap = hypot(xy, dz)
            status = "clear"
            if max(xy, dz) <= TOL or gap < required - TOL:
                status = (
                    "overlap"
                    if overlap > TOL and a.footprint.intersection(b.footprint).area > 1e-12
                    else "clearance"
                )
            yield dict(
                supply=key,
                room_air=mark,
                plan_gap_m=xy,
                vertical_gap_m=dz,
                gap_m=gap,
                required_m=required,
                status=status,
            )


def check(rows, evidence):
    nearest = min(rows, key=lambda r: (r["gap_m"], r["supply"], r["room_air"]))
    failed = [
        dict(supply=r["supply"], room_air=r["room_air"], gap_m=r["gap_m"], reason=r["status"])
        for r in rows
        if r["status"] != "clear"
    ]
    failures = [f"{r['supply']} / {r['room_air']} {r['reason']}" for r in failed]
    if (
        evidence["checks"] != len(rows)
        or evidence["design_accepted"] is not False
        or abs(nearest["gap_m"] - evidence["minimum_gap_m"]) > TOL
        or evidence["nearest"] != {k: nearest[k] for k in ("supply", "room_air")}
        or failures != evidence["failures"]
        or len(failed) != len(evidence["pairs"])
    ):
        raise ValueError("Recomputed minimum or clearance findings differ")
    for a, b in zip(failed, evidence["pairs"], strict=True):
        if abs(a["gap_m"] - b["gap_m"]) > TOL or any(a[k] != b[k] for k in ("supply", "room_air", "reason")):
            raise ValueError("Recomputed contact differs")
    return failures
