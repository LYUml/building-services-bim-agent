"""Review the setpoint decision in the reopened schedule and performance report."""

TITLE = "Heating setpoint decision"
HEADER = "Proposed heating setpoints    /    Confirm thermostat resolution"
START_HEADER = "Heating settings    /    Occupied above, preheat below    /    Local time    /    Confirm controls"


def label(key, zone):
    text = f"{key}  {zone['heat_c']:g} C"
    if "preheat" in zone:
        v = zone["preheat"]
        text += f" / {v['period']} {v['heat_c']:g}"
    return text


def schedule(level, annual, *, legacy=False):
    zones = annual["base"]["zones"]
    marks = [(r["key"], zones[r.get("zone_key", r["key"])]) for r in level["rooms"]]
    split = not legacy and any("preheat" in z for _, z in marks)
    yield 524, 422, START_HEADER if split else HEADER
    for i, (k, z) in enumerate(marks):
        x = 524 + 49 * i
        if not split:
            yield x, 409, label(k, z)
            continue
        yield x, 413, f"{k}  {z['heat_c']:g} C"
        if v := z.get("preheat"):
            yield x, 404, f"{v['period']}  {v['heat_c']:g} C"


def verify_sheet(export, sheet, level, annual, *, legacy=False):
    import ezdxf

    x0, y0 = sheet["window"][:2]
    scale = sheet["scale"]
    values = [
        ((t.dxf.insert.x - x0) / scale, (t.dxf.insert.y - y0) / scale, t.dxf.text)
        for t in ezdxf.readfile(export).modelspace().query("TEXT")
    ]
    actual = [(x, y, s) for x, y, s in values if 521 <= x <= 820 and 400 <= y <= 426]
    old = legacy and any(s == HEADER for _, _, s in actual)
    expected = list(schedule(level, annual, legacy=old))
    if len(actual) != len(expected) or any(
        [s for x, y, s in actual if abs(x - u) < 0.05 and abs(y - v) < 0.05] != [value]
        for u, v, value in expected
    ):
        raise ValueError("Reopened thermostat schedule " + sheet["number"])


def trial_fields(study, i):
    t = study["attempts"][i]
    first = study["attempts"][0]["cases"]
    name = (
        "Start " + str(i)
        if "preheat" in t
        else "Individual"
        if "room_heat_c" in t
        else "Initial"
        if not i
        else "Trial " + str(i)
    )
    heat = "Varies" if "room_heat_c" in t else f"{t['heating_c']:g}"
    if "cases" not in t:
        return [name, heat, "-", "-", "-", "-", t["reasons"][0]]
    data = t["cases"]
    heating = study.get("ventilation_pressure", {}).get("baseline", study["selected"])
    reason = "Selected" if i == heating and not t["reasons"] else "Feasible"
    if t["reasons"]:
        reason = t["reasons"][0]
        if len(t["reasons"]) > 1:
            reason += f" +{len(t['reasons']) - 1}"
    return [
        name,
        heat,
        *[f"{data[k]['total_kwh']:.2f}" for k in ("base", "near_rating")],
        *[
            f"{data[k]['total_kwh'] - first[k]['total_kwh']:+.2f}"
            for k in ("base", "near_rating")
        ],
        reason,
    ]


def zone_fields(study, k):
    before = study["attempts"][0]["cases"]
    after = study["attempts"][study["selected"]]["cases"]
    start, end = [c["base"]["rooms"][k] for c in (before, after)]
    return [
        k,
        f"{start['heat_c']:g}",
        f"{end['heat_c']:g}",
        str(end["hours"]),
        *[
            str(c[m]["rooms"][k]["sensitivity"])
            for m in ("base", "near_rating")
            for c in (before, after)
        ],
        f"{end['unmet_h']:.2f}",
    ]


def pages(study, b, page, row, txt, ink, rust):
    from . import pressure_report, radiant_report, shift_report

    pressure_report.pages(study, page, row, txt, ink, rust)
    radiant_report.pages(study, page, row, txt, ink, rust)
    shift_report.pages(study, page, row, txt, ink, rust)
    air = radiant_report.air_trials(study)
    initial = study["attempts"][0]["cases"]["base"]
    rooms = sorted(initial["rooms"])
    for start in range(0, len(rooms), 6):
        page(
            TITLE,
            "Two annual cooling capacity assumptions. Electricity in kWh. The rating sensitivity uses the same heating settings and cooling setpoint.",
        )
        cols = [41, 113, 170, 264, 360, 454, 544]
        row(
            122,
            cols,
            [
                "Setting",
                "Heat C",
                "Primary",
                "Rating",
                "Change P",
                "Change R",
                "Finding or decision",
            ],
            True,
        )
        for i, t in enumerate(air["attempts"]):
            if "fan_pa" not in t:
                row(146 + i * 15, cols, trial_fields(study, i))
        txt(
            37,
            275,
            study["reason"]
            + f"     /     Limit in each calculation   {study['max_extra_kwh']:g} kWh above the initial proposal",
            11,
            ink,
            True,
        )
        txt(
            37,
            296,
            "Only rooms missing an occupied comfort target are eligible. All settings keep the same equipment and cooling setpoint.",
            10,
        )
        s = b["simulation"]
        txt(
            37,
            324,
            f"Occupied hours meeting PMV and PPD at {s['sensitivity_ms']:g} m/s     /     Required fraction   {s['comfort_fraction']:.1%}     /     P and R refer to primary and rating",
            10,
            ink,
            True,
        )
        cols = [41, 104, 184, 259, 328, 414, 502, 587, 680]
        row(
            350,
            cols,
            [
                "Room",
                "Initial C",
                "Final C",
                "Hours",
                "P before",
                "P after",
                "R before",
                "R after",
                "P unmet h",
            ],
            True,
        )
        for j, k in enumerate(rooms[start : start + 6]):
            row(374 + 17 * j, cols, zone_fields(study, k))
        txt(37, 481, "Authority    /    " + study["source"], 10, ink)
        txt(
            37,
            502,
            "Check the installed thermostat resolution and verify local air speed. The zone model does not establish occupant air movement.",
            10,
            rust,
            True,
        )
        txt(
            37,
            523,
            "Plan records include all attempts and reasons. Revert by using the original settings and rechecking the original proposal.",
            10,
        )

    from . import zoned_control

    zoned_control.pages(air, page, row, txt, ink, rust)
    from . import preheat

    preheat.pages(study, page, row, txt, ink, rust)
    if "siting" in study:
        from bsa.split_system import wind_design

        wind_design.pages(
            study["siting"],
            page,
            row,
            txt,
            ink,
            rust,
            dedicated="balanced_ventilation" in (b.get("split") or {}),
        )


def verify_report(text, study):
    from . import zoned_control, pressure_report, radiant_report, shift_report

    pressure_report.verify(text, study)
    radiant_report.verify(text, study)
    shift_report.verify(text, study)
    air = radiant_report.air_trials(study)
    zoned_control.verify_report(text, air)
    from . import preheat

    preheat.verify_report(text, study)
    if "siting" in study:
        from bsa.split_system import wind_design

        wind_design.verify_report(text, study["siting"])
    body = " ".join(text.split())
    count = (len(study["attempts"][0]["cases"]["base"]["rooms"]) + 5) // 6
    if body.count(TITLE) != count or study["reason"] not in body:
        raise ValueError("Missing thermostat decision")
    for i in range(len(air["attempts"])):
        if "fan_pa" in study["attempts"][i]:
            continue
        if body.count(" ".join(trial_fields(study, i))) != count:
            raise ValueError("Missing thermostat trial " + str(i))
    for key in study["attempts"][0]["cases"]["base"]["rooms"]:
        if body.count(" ".join(zone_fields(study, key))) != 1:
            raise ValueError("Missing thermostat change " + key)
