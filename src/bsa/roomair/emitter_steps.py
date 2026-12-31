"""Check hydronic heat at the solver step. Interval minutes in SQL can be rounded."""

import numpy as np

from . import coil_steps
from .water_properties import water_cp

SIGNALS = {
    "conv_w": ("Baseboard Convective Heating Rate", "W"),
    "rad_w": ("Baseboard Radiant Heating Rate", "W"),
    "supply_c": ("Baseboard Water Inlet Temperature", "C"),
    "return_c": ("Baseboard Water Outlet Temperature", "C"),
    "kg_s": ("Baseboard Hot Water Mass Flow Rate", "kg/s"),
    "air_c": ("Baseboard Air Inlet Temperature", "C"),
}


def requests(k):
    return "".join(
        f"Output:Variable,{k} Emitter,{n},Detailed;\n" for n, _ in SIGNALS.values()
    )


def series(con, name, ids):
    selected = con.execute(
        "SELECT ReportDataDictionaryIndex,Name,Units FROM ReportDataDictionary "
        "WHERE KeyValue=? AND ReportingFrequency=?",
        (name, coil_steps.DETAIL),
    ).fetchall()
    index = {}
    for key, tag in SIGNALS.items():
        hits = [n for n, label, unit in selected if (label, unit) == tag]
        if len(hits) != 1:
            raise ValueError("Missing or duplicate emitter reading " + key)
        index[hits[0]] = key
    cols = ",".join("?" for column in index)
    records = con.execute(
        "SELECT ReportDataDictionaryIndex,TimeIndex,Value FROM ReportData "
        f"WHERE ReportDataDictionaryIndex IN ({cols})",
        tuple(index),
    )
    samples = np.fromiter(
        records, dtype=[("column", "i8"), ("time", "i8"), ("value", "f8")]
    )
    data = {}
    for i, key in index.items():
        rows = samples[samples["column"] == i]
        if not np.array_equal(rows["time"], ids):
            rows = rows[np.argsort(rows["time"])]
        if not np.array_equal(rows["time"], ids):
            raise ValueError("Misaligned emitter readings " + key)
        data[key] = rows["value"].copy()
    return data


def check(p, x, group, water_j, hourly_j, minutes, ua, occupied):
    point = p["rating"]
    if not np.isclose(ua, point["ua_w_k"], rtol=1e-7, atol=1e-6):
        raise ValueError("Emitter heat transfer coefficient differs from rating")
    if (
        set(x) != SIGNALS.keys()
        or len(hourly_j) != len(occupied)
        or any(
            a.shape != group.shape or not np.isfinite(a).all()
            for a in (*x.values(), minutes, water_j)
        )
        or (minutes <= 0).any()
        or min(group) < 0
        or max(group) >= len(hourly_j)
        or not np.array_equal(
            np.bincount(group, weights=minutes), np.full(len(hourly_j), 60)
        )
    ):
        raise ValueError("Incomplete hydronic operating steps")
    if not np.allclose(
        np.bincount(group, weights=water_j), hourly_j, rtol=1e-8, atol=1e-5
    ):
        raise ValueError("Inconsistent hourly water heat")
    flow = x["kg_s"]
    supply = x["supply_c"]
    ret = x["return_c"]
    power = x["conv_w"] + x["rad_w"]
    live = power > 0
    if (
        (water_j < 0).any()
        or (flow < 0).any()
        or (power < 0).any()
        or not np.array_equal(water_j > 0, live)
        or not np.array_equal(flow > 0, live)
        or (supply[live] <= ret[live]).any()
        or (ret[live] < 0).any()
        or (flow > point["max_kg_s"] + 1e-8).any()
        or not np.allclose(
            power * p["radiant_fraction"], x["rad_w"], rtol=1e-8, atol=1e-6
        )
    ):
        raise ValueError("Inconsistent hydronic power, flow or water temperatures")
    calculated = (
        flow[live] * water_cp(supply[live]) * (supply[live] - ret[live])
    )
    if not np.allclose(calculated, power[live], rtol=1e-6, atol=1e-4):
        raise ValueError("Emitter water heat balance")
    seconds = np.zeros_like(power, dtype=float)
    seconds[live] = water_j[live] / power[live]
    total = np.bincount(group, weights=seconds)
    continuous = np.bincount(group, weights=~live) == 0
    if (
        np.any(np.abs(seconds[live] - minutes[live] * 60) > 60.0001)
        or np.any(total > 3600.001)
        or np.any(abs(total[continuous] - 3600) > 0.001)
    ):
        raise ValueError("Inconsistent hydronic step duration")
    peak = None
    if live.any():
        i = int(power.argmax())
        peak = dict(
            step=i + 1,
            hour_ending=int(group[i]) + 1,
            seconds=float(seconds[i]),
            occupied=bool(occupied[group[i]]),
            heat_w=float(power[i]),
            **{k: float(x[k][i]) for k in ("supply_c", "return_c", "kg_s", "air_c")},
        )
    return dict(
        ua_w_k=ua,
        steps=len(group),
        active_steps=int(live.sum()),
        peak=peak,
        hourly_peak_w=float(max(hourly_j) / 3600),
        max_flow_kg_s=float(flow.max()),
        occupied_peak_w=float(power[occupied[group]].max(initial=0)),
        above_rated_steps=int((power > p["rated_w"] + 1e-4).sum()),
        rounded_steps=int((abs(seconds[live] - minutes[live] * 60) > 1e-4).sum()),
        max_error_w=float(np.abs(calculated - power[live]).max(initial=0)),
    )


def observe(con, p, name, clock, water_j, hourly_j, sizes, occupied):
    ids, group = clock
    stamps = np.array(
        con.execute(
            "SELECT TimeIndex,Interval FROM Time WHERE IntervalType=-1 "
            "AND COALESCE(WarmupFlag,0)=0 ORDER BY TimeIndex"
        ).fetchall()
    )
    if not np.array_equal(stamps[:, 0], ids):
        raise ValueError("Emitter step clock")
    ua = sizes[name, "U-Factor times Area", "W/C"]
    return check(
        p, series(con, name, ids), group, water_j, hourly_j, stamps[:, 1], ua, occupied
    )
