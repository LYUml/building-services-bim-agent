"""Track programmed duty separately from moved or replaced split circuits."""

import math

from bsa.roomair import program

TITLE = "Room operation before and after the change"


def snapshot(annual, brief, native):
    """Bind each thermal room once, even if it has several indoor units."""
    base = annual["base"]
    run = base["operation"]
    periods = program.periods(brief["simulation"])
    if run["periods"] != periods:
        raise ValueError("Changed ventilation or occupancy hours")
    result = {}
    comments = {}
    thermostats = {}
    for key, zone in base["zones"].items():
        gains = zone["program"]
        comments[key] = [gains["use"], program.comment(gains)]
        n = run["occupied_h"]
        if (
            gains["duty_periods"] != periods
            or gains["occupied_hours"] != n
            or not math.isclose(gains["min_on_lps"], gains["outdoor_lps"], abs_tol=1e-6)
        ):
            raise ValueError("Inconsistent scheduled outdoor air " + key)
        heat, cool = zone["heat_c"], brief["loads"]["cool_c"]
        start = zone.get("preheat")
        note = f"Heat {heat:g} C / Cool {cool:g} C / Proposed"
        if start:
            note += f" / Preheat {start['period']} local at {start['heat_c']:g} C"
        if "ventilation_pressure" in brief.get("control_study", {}):
            original = brief["room_program"]["uses"][gains["use"]]["outdoor"]["fan_pa"]
            applied = gains["fan_pa"]
            if applied > original or (applied < original) != ("sizing_fan_w" in gains):
                raise ValueError(
                    "Inconsistent fan pressure on reopened revision " + key
                )
            if applied < original:
                note += f" / OA {applied:g} Pa"
        thermostats[key] = note
        counts = []
        for test in ("comfort", "sensitivity"):
            case = zone[test]
            if case["hours"] != n or not 0 <= case["inside_hours"] <= n:
                raise ValueError("Inconsistent occupied comfort hours " + key)
            counts.append(case["inside_hours"])
        fields = (
            "use",
            "people",
            "sensible_w",
            "latent_w",
            "outdoor_lps",
            "fan_pa",
            "fan_efficiency",
        )
        result[key] = dict(
            program={
                **{k: gains[k] for k in fields},
                **(dict(dedicated_pair=True) if gains.get("dedicated_pair") else {}),
            },
            controls=dict(
                heat_c=heat,
                cool_c=cool,
                preheat=start,
                periods=periods,
                solar_target=key in base.get("solar_targets", []),
            ),
            worst_passing_h=min(counts),
            occupied_h=n,
            unmet_h=zone["unmet_heating_h"] + zone["unmet_cooling_h"],
        )
    if not result or native["survey"].get("program") != comments:
        raise ValueError("Different room programme on reopened revision")
    if "control_study" in brief and native["survey"].get("control") != thermostats:
        raise ValueError("Different thermostat settings on reopened revision")
    return dict(
        rooms=result,
        hvac_kwh=base["hvac_kwh"],
        hvac_peak_kw=base.get("hvac_peak_hour_kw"),
    )


def changed(before, after):
    a, b = before["rooms"], after["rooms"]
    if a.keys() != b.keys():
        raise ValueError("Different operating scope")
    return {
        field: sorted(k for k in a if a[k][field] != b[k][field])
        for field in ("program", "controls")
    }


def compare(previous, annual, brief, native):
    if any("operation" not in a["base"] for a in (previous["annual"], annual)):
        return {}
    original = snapshot(previous["annual"], previous["brief"], previous["native"])
    revised = snapshot(annual, brief, native)
    return dict(
        operation=dict(
            previous=original, current=revised, changed=changed(original, revised)
        )
    )


def labels(change):
    if "operation" not in change:
        return {}
    op = change["operation"]
    diff = changed(op["previous"], op["current"])
    if op["changed"] != diff or change["rooms"].keys() != op["current"]["rooms"].keys():
        raise ValueError("Incorrect operating change inventory")
    return dict(program_changed=diff["program"], controls_changed=diff["controls"])


def rows(data, keys):
    for k in keys:
        for name, label in (("previous", "Before"), ("current", "After")):
            r = data[name]["rooms"][k]
            p, c = r["program"], r["controls"]
            t = c["preheat"]
            yield [
                k,
                label,
                str(p["people"]),
                f"{p['outdoor_lps']:.2f}",
                f"{c['heat_c']:g} / {c['cool_c']:g}",
                f"{t['period']} at {t['heat_c']:g}" if t else "-",
                f"{r['worst_passing_h']} / {r['occupied_h']}",
                f"{r['unmet_h']:.2f}",
            ]


def totals(data):
    def peak(q):
        v = q["hvac_peak_kw"]
        return f"{v:.3f}" if v is not None else "unavailable"

    a, b = data["previous"], data["current"]
    return (
        f"HVAC electricity    {a['hvac_kwh']:.2f} to {b['hvac_kwh']:.2f} kWh"
        f"    /    Peak hourly HVAC demand    {peak(a)} to {peak(b)} kW"
    )


def summary(data, keys):
    for group, title in (
        ("program", "Room programme or outdoor air"),
        ("controls", "Setpoints, startup, periods or solar targets"),
    ):
        marks = ", ".join(k for k in keys if k in data["changed"][group])
        yield title + "    /    " + (marks or "Unchanged on this page")
    pressure = []
    for k in keys:
        a, b = [
            data[v]["rooms"][k]["program"]["fan_pa"] for v in ("previous", "current")
        ]
        if a != b:
            pressure.append(f"{k} {a:g} to {b:g}")
    if pressure:
        yield "Outdoor fan pressure in Pa    /    " + "    /    ".join(pressure)


def chunks(data):
    keys = sorted(data["current"]["rooms"])
    for i in range(0, len(keys), 7):
        yield keys[i : i + 7]


def pages(data, page, row, txt, ink, rust):
    for keys in chunks(data):
        page(
            TITLE,
            "Primary model, one row pair per thermal room. Lower passing count at the two occupied air speeds. Preheat times are local.",
        )
        xs = [40, 107, 192, 262, 355, 457, 586, 713]
        row(
            124,
            xs,
            [
                "Room",
                "Issue",
                "People",
                "OA L/s",
                "Heat / cool C",
                "Preheat C",
                "Pass / occ h",
                "Unmet h",
            ],
            True,
        )
        for j, values in enumerate(rows(data, keys)):
            row(149 + j * 17 + (j // 2) * 4, xs, values)
        for j, line in enumerate(summary(data, keys)):
            txt(37, 426 + j * 19, line, 10, ink)
        txt(37, 478, totals(data), 11, ink, True)
        txt(
            37,
            507,
            "Totals cover the full issue. Changes in use, loads or schedules affect electricity. Avoid attributing the difference to one control.",
            10,
        )
        txt(
            37,
            529,
            "Outdoor air is the modelled duty of a separate balanced system. Verify actual airflow and control settings on site.",
            10,
            rust,
        )


def verify_report(body, data):
    if body.count(TITLE) != sum(1 for _ in chunks(data)):
        raise ValueError("Operating comparison page count")
    for keys in chunks(data):
        for line in (*summary(data, keys), totals(data)):
            if " ".join(line.split()) not in body:
                raise ValueError("Operating change summary")
        for values in rows(data, keys):
            if body.count(" ".join(values)) != 1:
                raise ValueError("Operating comparison row " + values[0])
