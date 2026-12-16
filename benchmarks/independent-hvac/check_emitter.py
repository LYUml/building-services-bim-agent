"""Read-only crosscheck of the hot water emitter trials on the fixed development task."""

import math
from datetime import date

import numpy as np

from check_program import require
from check_split_change import duty, programme


def capacity(t):
    # Pure water values around the authorized heating conditions in this study.
    require(np.all((t >= 20) & (t <= 80)), "Outside water check range")
    return np.interp(
        t,
        np.arange(20, 81, 5),
        [4181, 4179, 4180, 4180, 4180, 4180, 4181, 4183, 4185, 4188, 4192, 4196, 4200],
    )


def equal(a, b, why):
    require(np.allclose(a, b, rtol=1e-7, atol=1e-5), "Water trial " + why)


def rating(config, opt, temp, air, load, point):
    w = opt["rated_w"]
    mean = temp - config["drop_k"] / 2
    flow = w / 4180 / config["drop_k"]
    max_flow = flow * 983.2 / 990
    hot = mean + w / (2 * flow * capacity(mean))
    ret = 2 * mean - hot
    c_air = 1005 * (0.0062 + 0.0000275 * w)
    out = 18 + w / c_air
    for k, v in dict(
        supply_c=temp,
        rating_air_c=18,
        rating_leave_c=out,
        rating_inlet_c=hot,
        rating_outlet_c=ret,
        air_c=air,
        heating_w=load,
        max_kg_s=max_flow,
    ).items():
        equal(point[k], v, k)
    if not 1e-5 <= flow <= 10:
        reason = "Unsupported rating flow"
    elif out >= hot or ret <= 18:
        reason = "Rating temperature cross"
    elif air >= temp:
        reason = "No heating temperature difference"
    else:
        reason = None
        a, b = hot - out, ret - 18
        ua = w * math.log(a / b) / (a - b) if a != b else w / a
        c_water = max_flow * capacity(temp)
        low = min(c_air, c_water)
        relative = low / max(c_air, c_water)
        ntu = ua / low
        efficiency = -math.expm1(
            ntu**0.22 / relative * math.expm1(-relative * ntu**0.78)
        )
        power = efficiency * low * (temp - air)
        for k, v in dict(
            ua_w_k=ua,
            effectiveness=efficiency,
            full_flow_w=power,
            return_c=temp - power / c_water,
            residual_w=max(0, load - power),
        ).items():
            equal(point[k], v, k)
    require(point["reason"] == reason, "Water rating rejection")
    return reason


def options(brief, zones, study, body):
    data = study["radiant"]
    config = brief["control_study"]["radiant"]
    values = [config["supply_c"], *config.get("fallback_supply_c", [])]
    require(
        values == sorted(set(values)) and max(values) <= 80,
        "Approved supply temperatures",
    )
    expected = [
        (key, i) for key in data["targets"] for i in range(len(config["options"]))
    ]
    require(
        expected == [(r["zone"], r["option"]) for r in data["sizing"]],
        "Incomplete water sizing",
    )
    approved = []
    for item in data["sizing"]:
        key = item["zone"]
        i = item["option"]
        mode = config["options"][i]
        room = zones[key]
        load = duty(brief, room, programme(brief, room), study)["heating_w"]
        air = study.get("heat_c", {}).get(key, brief["loads"]["heat_c"])
        require(0 < len(item["points"]) <= len(values), "Water proposals")
        for j, point in enumerate(item["points"]):
            reason = rating(config, mode, values[j], air, load, point)
            line = f"{key} {i + 1} {mode['rated_w']:g} {values[j]:g} {point['rating_leave_c']:.2f} {air:g} {load:.1f} "
            if reason:
                line += "- - " + reason
            else:
                require(
                    j + 1 == len(item["points"]),
                    "Skipped a feasible supply temperature",
                )
                line += f"{point['full_flow_w']:.1f} {point['residual_w']:.1f} " + (
                    "Fallback trial" if j else "Trial"
                )
            require(body.count(line) == 1, "Water sizing report " + key)
        require(
            item["eligible"] is (reason is None)
            and (not reason or len(item["points"]) == len(values)),
            "Unexplained water alternative",
        )
        if not reason:
            approved.append((key, mode, point))
    for (key, mode, point), test in zip(approved, data["trials"], strict=True):
        actual = study["attempts"][test["index"]]["radiant"]
        require(
            actual["rating"] == point
            and actual["supply_c"] == point["supply_c"]
            and actual["rated_w"] == mode["rated_w"]
            and actual["radiant_fraction"] == mode["radiant_fraction"],
            "Water setting mismatch " + key,
        )
    return [(k, o) for k, o, _ in approved]


def signals(db, name):
    def readings():
        for idx, mo, d, h, minute, dt in db.execute(
            "SELECT TimeIndex,Month,Day,Hour,Minute,Interval FROM Time WHERE IntervalType=-1 AND COALESCE(WarmupFlag,0)=0 ORDER BY TimeIndex"
        ):
            yield (
                idx,
                (date(2025, mo, d).timetuple().tm_yday - 1) * 24 + h + int(minute > 0),
                dt,
            )

    times = np.fromiter(readings(), dtype=[("idx", "i8"), ("hour", "i8"), ("dt", "i8")])
    require(
        len(times) > 0 and set(times["hour"]) == set(range(1, 8761)), "Emitter calendar"
    )
    ids = db.execute(
        "SELECT ReportDataDictionaryIndex,Name,Units FROM ReportDataDictionary WHERE KeyValue=? AND ReportingFrequency='HVAC System Timestep' ORDER BY ReportDataDictionaryIndex",
        (name,),
    ).fetchall()
    columns = [(n, u) for _, n, u in ids]
    require(len(set(columns)) == len(ids) and len(ids) >= 7, "Emitter signals")
    rows = np.fromiter(
        db.execute(
            "SELECT ReportDataDictionaryIndex,TimeIndex,Value FROM ReportData WHERE ReportDataDictionaryIndex IN (SELECT ReportDataDictionaryIndex FROM ReportDataDictionary WHERE KeyValue=? AND ReportingFrequency='HVAC System Timestep')",
            (name,),
        ),
        dtype=[("col", "i8"), ("idx", "i8"), ("reading", "f8")],
    )
    require(
        len(rows) == len(ids) * len(times) and np.isfinite(rows["reading"]).all(),
        "Missing emitter step",
    )
    samples = rows[np.lexsort((rows["col"], rows["idx"]))].reshape(len(times), len(ids))
    require(
        (samples["idx"] == times["idx"][:, None]).all()
        and (samples["col"] == np.array([i for i, _, _ in ids])).all(),
        "Duplicate emitter step",
    )

    def get(var, unit):
        return samples["reading"][:, columns.index(("Baseboard " + var, unit))]

    return times, get


def verify(db, p, r, body, number, tag):
    key = p["key"]
    name = key + " EMITTER"
    q = p["rating"]
    (ua,) = db.execute(
        "SELECT Value FROM ComponentSizes WHERE CompName=? AND Description='U-Factor times Area' AND Units='W/C'",
        (name,),
    ).fetchone()
    equal(ua, q["ua_w_k"], "engine UA")
    equal(r["ua_w_k"], ua, "recorded UA")
    times, get = signals(db, name)
    h = times["hour"]
    dt = times["dt"]
    occupied = np.isin((h - 1) % 24, range(8, 17))
    flow = get("Hot Water Mass Flow Rate", "kg/s")
    water = get("Water Inlet Temperature", "C")
    back = get("Water Outlet Temperature", "C")
    enter = get("Air Inlet Temperature", "C")
    hot = get("Hot Water Energy", "J")
    radiant = get("Radiant Heating Rate", "W")
    heat = radiant + get("Convective Heating Rate", "W")
    live = hot > 0
    equal(radiant, heat * p["radiant_fraction"], "output split")
    require(
        (flow >= 0).all()
        and (hot >= 0).all()
        and (heat >= 0).all()
        and (back[live] >= 0).all()
        and (back[live] < water[live]).all()
        and np.array_equal(flow > 0, live)
        and np.array_equal(heat > 0, live)
        and np.all(flow <= q["max_kg_s"] + 1e-8),
        "Water flow",
    )
    w = capacity(water[live]) * (water[live] - back[live]) * flow[live]
    require(np.allclose(w, heat[live], rtol=1e-6, atol=1e-4), "Water heat")
    error = float(abs(w - heat[live]).max(initial=0))
    equal(r["max_error_w"], error, "water balance residual")
    hours = np.bincount(h - 1, weights=hot) / 3600
    seconds = np.divide(hot, heat, out=np.zeros_like(hot), where=live)
    duration = np.bincount(h - 1, weights=seconds)
    off = np.bincount(h - 1, weights=~live)
    require(
        np.all(duration <= 3600.001)
        and np.all(abs(duration[off == 0] - 3600) <= 0.001)
        and np.all(abs(seconds[live] - 60 * dt[live]) <= 60.0001),
        "Water operating duration",
    )
    require(
        (dt > 0).all() and np.all(np.bincount(h - 1, weights=dt) == 60),
        "Water time base",
    )
    require(
        (r["active_steps"], r["steps"], r["rounded_steps"], r["above_rated_steps"])
        == (
            int(live.sum()),
            len(times),
            int(np.count_nonzero(abs(seconds[live] - 60 * dt[live]) > 1e-4)),
            int(np.count_nonzero(heat > p["rated_w"] + 1e-4)),
        ),
        "Water step count",
    )
    peak_use = heat[occupied].max()
    equal(r["max_flow_kg_s"], flow.max(), "max flow")
    equal(r["hourly_peak_w"], hours.max(), "hourly peak")
    equal(r["occupied_peak_w"], peak_use, "occupied peak")
    line = f"{number} {key} {tag} {hours.max():.1f} {peak_use:.1f} "
    if live.any():
        i = heat.argmax()
        peak = r["peak"]
        require(
            peak["step"] == i + 1
            and peak["hour_ending"] == h[i]
            and peak["occupied"] == bool(occupied[i]),
            "Peak hour",
        )
        for k, v in dict(
            heat_w=heat[i],
            seconds=seconds[i],
            supply_c=water[i],
            return_c=back[i],
            air_c=enter[i],
            kg_s=flow[i],
        ).items():
            equal(peak[k], v, "peak " + k)
        flag = "Yes" if occupied[i] else "No"
        line += f"{heat[i]:.1f} {h[i]} {flag} {enter[i]:.2f} {water[i]:.2f} {back[i]:.2f} {flow[i] * 1000:.2f}"
    else:
        require(r["peak"] is None, "Inactive emitter peak")
        line += " ".join(["-"] * 7)
    require(body.count(line) == 1, "Water peak report " + key)
    return dict(
        steps=len(times),
        peak_w=float(heat.max()),
        peak_in_use_w=float(peak_use),
        error_w=error,
    )
