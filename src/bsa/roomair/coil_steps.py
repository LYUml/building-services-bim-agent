"""Resolve same-hour heating and cooling using the actual HVAC reporting steps."""

import numpy as np

from .simulation_time import DETAIL as DETAIL

METERS = (
    (" HEATING COIL", "Heating Coil Heating Energy"),
    (" COOLING COIL", "Cooling Coil Total Cooling Energy"),
)


def requests(rooms):
    return "".join(
        f"Output:Variable,{room['key']} PTHP{suffix},{name},Detailed;\n"
        for room in rooms
        for suffix, name in METERS
    )


def clock(con, hours):
    """Use the hourly record boundaries, including shortened HVAC solver steps."""
    steps = np.asarray(
        con.execute(
            "SELECT TimeIndex,Month,Day,Hour,Minute FROM Time WHERE IntervalType=-1 "
            "AND COALESCE(WarmupFlag,0)=0 ORDER BY TimeIndex"
        ).fetchall()
    )
    if not len(steps) or len(hours) != 8760:
        raise ValueError("Missing HVAC simulation clock")
    group = np.searchsorted(hours, steps[:, 0])
    if group[-1] >= len(hours) or not np.all(np.bincount(group, minlength=len(hours))):
        raise ValueError("Missing HVAC step coverage")
    dates = np.asarray(
        con.execute(
            "SELECT Month,Day,Hour FROM Time WHERE IntervalType=1 AND Interval=60 "
            "AND COALESCE(WarmupFlag,0)=0 ORDER BY TimeIndex"
        ).fetchall()
    )
    last = np.r_[group[1:] != group[:-1], True]
    if not (
        np.array_equal(steps[last, 1:4], dates)
        and (steps[last, 4] == 0).all()
        and np.array_equal(steps[:, 1:3], dates[group, :2])
        and np.array_equal(steps[:, 3] + (steps[:, 4] > 0), dates[group, 2])
    ):
        raise ValueError("Unaligned HVAC step times")
    return steps[:, 0], group


def values(con, key, name, ids):
    hits = con.execute(
        "SELECT ReportDataDictionaryIndex FROM ReportDataDictionary "
        "WHERE KeyValue=? AND Name=? AND Units='J' AND ReportingFrequency=?",
        (key, name, DETAIL),
    ).fetchall()
    if len(hits) != 1:
        raise ValueError("Missing or duplicate detailed coil meter " + key)
    records = con.execute(
        "SELECT TimeIndex,Value FROM ReportData WHERE ReportDataDictionaryIndex=? ORDER BY TimeIndex",
        hits[0],
    )
    rows = np.fromiter(records, dtype=[("id", "i8"), ("v", "f8")])
    if not np.array_equal(ids, rows["id"]):
        raise ValueError("Misaligned detailed coil meter " + key)
    return rows["v"]


def analyse(group, heat, cool, heating_hourly, cooling_hourly):
    for q, h in ((heat, heating_hourly), (cool, cooling_hourly)):
        if (
            q.shape != group.shape
            or (q < 0).any()
            or not np.isfinite(q).all()
            or not np.allclose(np.bincount(group, weights=q), h, atol=1e-5, rtol=1e-8)
        ):
            raise ValueError("Detailed coil energy differs from hourly totals")
    overlap = (heat > 0) & (cool > 0)
    same = (heating_hourly > 0) & (cooling_hourly > 0)
    together = np.bincount(group[overlap], minlength=len(same)) > 0
    if np.any(together & ~same):
        raise ValueError("Inconsistent coil activity")
    events = []
    for h in np.flatnonzero(same):
        lo, hi = np.searchsorted(group, [h, h + 1])
        hot = heat[lo:hi] > 0
        cold = cool[lo:hi] > 0
        if not hot.any() or not cold.any():
            raise ValueError("Missing HVAC event")
        both = hot & cold
        first = (
            "both"
            if hot.argmax() == cold.argmax()
            else ("heat" if hot.argmax() < cold.argmax() else "cool")
        )
        events.append(
            dict(
                hour_ending=int(h) + 1,
                first=first,
                overlap_steps=int(both.sum()),
                heating_j=float(heating_hourly[h]),
                cooling_j=float(cooling_hourly[h]),
            )
        )
    return dict(
        steps=len(group),
        same_step_h=int(together.sum()),
        same_step_count=int(overlap.sum()),
        separate_steps_h=int((same & ~together).sum()),
        heating_overlap_kwh=float(heat[overlap].sum() / 3.6e6),
        cooling_overlap_kwh=float(cool[overlap].sum() / 3.6e6),
        hours=events,
    )


def trace(con, rooms, clock_data, values_hourly):
    result = {}
    ids, group = clock_data
    for k in rooms:
        meters = [(k + " PTHP" + suffix, name) for suffix, name in METERS]
        result[k] = analyse(
            group,
            *(values(con, part, name, ids) for part, name in meters),
            *(values_hourly(part, name) for part, name in meters),
        )
    return result


def enabled(b, mode):
    return mode in ("base", "near_rating") and "preheat" in b.get("control_study", {})


def check(before, after, mode):
    if before.keys() != after.keys():
        raise ValueError("Missing HVAC step comparison")
    return [
        f"{mode} {k} same-step heating and cooling"
        for k, q in after.items()
        if q["same_step_count"] > before[k]["same_step_count"]
        or q["same_step_h"] > before[k]["same_step_h"]
        or any(
            q[x] > before[k][x] + 1e-8
            for x in ("heating_overlap_kwh", "cooling_overlap_kwh")
        )
    ]


TITLE = "Heating and cooling at HVAC time steps"
NOTE = "A shared hour can contain a mode change. Only the overlap columns count both coils reporting heat transfer in one simulation step."


def entries(study):
    for number, trial in enumerate(study["attempts"]):
        for mode, tag in (("base", "P"), ("near_rating", "R")):
            record = trial.get("cases", {}).get(mode, {})
            for k, q in sorted(record.get("coil_steps", {}).items()):
                ids = q["hours"]
                first = next((e for e in ids if e["overlap_steps"]), None)
                yield [
                    str(number + 1),
                    tag,
                    k,
                    str(q["steps"]),
                    str(len(ids)),
                    str(q["separate_steps_h"]),
                    str(q["same_step_h"]),
                    str(q["same_step_count"]),
                    str(first["hour_ending"]) if first else "-",
                    f"{q['heating_overlap_kwh']:.3f} / {q['cooling_overlap_kwh']:.3f}",
                ]


def pages(study, page, row, txt, ink, rust):
    lines = list(entries(study))
    for i in range(0, len(lines), 14):
        page(
            TITLE,
            f"Case 1 is the original design. Selected case {study['selected'] + 1}. P is the primary run and R is the rating sensitivity.",
        )
        xs = [40, 81, 126, 189, 260, 342, 420, 501, 590, 666]
        row(
            123,
            xs,
            [
                "Case",
                "Run",
                "Zone",
                "Steps",
                "Shared h",
                "Split h",
                "Overlap h",
                "Overlap steps",
                "First h",
                "Overlap kWh H / C",
            ],
            True,
        )
        for j, line in enumerate(lines[i : i + 14]):
            row(148 + j * 20, xs, line)
        txt(37, 450, NOTE, 10, ink, True)
        txt(
            37,
            475,
            "Split hours have separate heating and cooling steps. First h is the first hour ending with overlap. H and C are thermal energies.",
        )
        txt(
            37,
            498,
            "See annual.json under coil_steps for the hour numbers, first mode and coil energies. Recordings cover each thermal room as a whole.",
        )
        txt(
            37,
            522,
            "This comparison cannot prove on-site operation or compressor cycling. Check the controller sequence and field logs.",
            10,
            rust,
            True,
        )


def verify(body, study):
    lines = list(entries(study))
    if (
        body.count(TITLE) != (len(lines) + 13) // 14
        or body.count(NOTE) != (len(lines) + 13) // 14
        or any(body.count(" ".join(row)) != 1 for row in lines)
    ):
        raise ValueError("Changed HVAC time-step comparison")
