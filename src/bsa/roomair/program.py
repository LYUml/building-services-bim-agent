"""Model, present and verify a room programme. See room_use for source and load rules."""

from .room_use import (
    design_gains as design_gains,
    number as number,
    outdoor_air as outdoor_air,
    reference as reference,
    requirements as requirements,
    validate as validate,
)
from .occupancy_schedule import (
    periods as periods,
    validate_hours as validate_hours,
)
from .intake.objects import FLOW as FLOW, POWER as POWER


def schedule(put, config, *, operating=False):
    if operating:
        validate_hours(config)
    active = config["operating_hours" if operating else "awake_hours"]
    hours = []
    for i in range(1, 25):
        hours.extend([f"Until: {i:02d}:00", int(i in active)])
    put(
        "Schedule:Compact",
        "Running" if operating else "Occupied",
        "Fraction",
        "Through: 12/31",
        "For: AllDays",
        *hours,
    )


def objects(put, k, p):
    # Explicit heat inputs keep the specified sensible / latent split.
    for label, frac in [("sensible", 0), ("latent", 1)]:
        put(
            "OtherEquipment",
            k + label,
            "None",
            k,
            "Occupied",
            "EquipmentLevel",
            p[label + "_w"],
            "",
            "",
            frac,
            0,
            0,
        )
    if "fan_each_w" not in p:
        if (
            p.get("ventilation_system")
            != "Central outdoor air with balanced general extract"
        ):
            raise ValueError("Missing ventilation system")
        return
    from .intake.objects import ventilation

    ventilation(put, k, "Running" if "duty_periods" in p else "Occupied",
                "Balanced", p["outdoor_lps"], p["fan_pa"], p["fan_efficiency"])


SENSIBLE = "Other Equipment Convective Heating Energy"
LATENT = "Other Equipment Latent Gain Energy"
TITLE = "Occupied loads and outdoor air"


def reconcile(room, b, awake, val, equal, *, operating=None):
    k = room["key"]
    gains = design_gains(room, b)
    flow = val(k, FLOW, "m3/s") * 1000
    fans = val(k, POWER) / 3600000
    if ("duty_periods" in gains) != (operating is not None):
        raise ValueError("Missing or unexpected ventilation hours " + k)
    on = awake if operating is None else operating
    equal(flow, on * gains["outdoor_lps"], k + " outdoor flow")
    equal(fans, on * 2 * gains["fan_each_w"] / 1000, k + " balanced ventilation fans")
    for source, code, watt in (
        ("SENSIBLE", SENSIBLE, "sensible_w"),
        ("LATENT", LATENT, "latent_w"),
    ):
        equal(
            val(k + source, code) / 3600, awake * gains[watt], k + " occupied " + source
        )
    return dict(
        **gains,
        occupied_hours=int(awake.sum()),
        min_on_lps=float(flow[on].min()),
        max_off_lps=float(flow[~on].max()) if (~on).any() else None,
        volume_m3=float(flow.sum() * 3.6),
        vent_fans_kwh=float(fans.sum()),
    ), fans


def comment(p):
    system = "Proposed pair" if p.get("dedicated_pair") else "Existing balanced"
    line = f"People {p['people']} / OA {p['outdoor_lps']:.2f} L/s / {system} / Verify"
    if "duty_periods" in p:
        duty = p["duty_periods"]
        line += f" / Air {duty['air']} / Occupied {duty['people']} local"
    return line


def verify_native(receipt, rows):
    expected = {
        row["key"]: [row["program"]["use"], comment(row["program"])]
        for row in rows
        if row.get("zone_key", row["key"]) == row["key"]
    }
    if receipt["survey"].get("program") != expected:
        raise ValueError("Reopened RVT room use, occupants or outdoor air")


def label(k, p, zone=None):
    if zone and zone != k:
        return f"{k} in {zone}"
    return f"{k}  {p['people']}p  {p['outdoor_lps']:.2f}"


def plan_header(annual):
    schedule = annual["base"].get("operation")
    if schedule is None:
        return "Design people and outdoor L/s    /    Existing balanced air    /    Verify on site"
    periods = schedule["periods"]
    duty = f"Air {periods['air']}    /    Occupied {periods['people']} local"
    if len(duty) > 66:
        duty = "Daily air and occupancy periods in performance report"
    if "balanced_ventilation" in annual.get("services", {}):
        return "People and outdoor L/s    /    Ventilation from M-301    /    " + duty
    return "People and outdoor L/s    /    Verify balanced air    /    " + duty


def verify_sheet(export, sheet, level, annual):
    import ezdxf

    x0, y0 = sheet["window"][:2]
    scale = sheet["scale"]
    texts = [
        ((e.dxf.insert.x - x0) / scale, (e.dxf.insert.y - y0) / scale, e.dxf.text)
        for e in ezdxf.readfile(export).modelspace().query("TEXT")
    ]
    if "operation" in annual["base"] and [
        s for x, y, s in texts if abs(x - 524) < 0.05 and abs(y - 395) < 0.05
    ] != [plan_header(annual)]:
        raise ValueError("Reopened ventilation hours on " + sheet["number"])
    for i, r in enumerate(level["rooms"]):
        k = r["key"]
        p = annual["base"]["zones"][r.get("zone_key", k)]["program"]
        if [
            s
            for x, y, s in texts
            if abs(x - (524 + 49 * i)) < 0.05 and abs(y - 380) < 0.05
        ] != [label(k, p, r.get("zone_key"))]:
            raise ValueError("Reopened headcount or ventilation " + k)


def fields(k, p):
    return [
        k,
        p["use"],
        str(p["people"]),
        f"{p['sensible_w']:.0f}",
        f"{p['latent_w']:.0f}",
        p["method"],
        f"{p['outdoor_lps']:.2f}",
        f"{p['min_on_lps']:.2f}",
        f"{p['vent_fans_kwh']:.2f}",
    ]


def pages(zones, b, page, row, txt, ink, rust):
    keys = sorted(zones)
    for first in range(0, len(keys), 6):
        page(
            TITLE,
            "Room gains are heat from people. Outdoor L/s refer to a separate balanced system at standard density. Fan energy includes supply and exhaust.",
        )
        cols = [40, 93, 214, 281, 365, 443, 520, 611, 706]
        row(
            122,
            cols,
            [
                "Room",
                "Use",
                "People",
                "Sens W",
                "Lat W",
                "Rule",
                "OA L/s",
                "Min L/s",
                "Fans kWh",
            ],
            True,
        )
        txt(37, 275, "Outdoor duty and sources", 13, ink, True)
        txt(
            37,
            296,
            "Components in L/s     /     People + floor area + fixed rate + air changes. The rule selects either their sum or the highest term.",
            10,
        )
        for i, k in enumerate(keys[first : first + 6]):
            p = zones[k]["program"]
            row(147 + i * 18, cols, fields(k, p))
            c = p["components_lps"]
            value = "   /   ".join(
                f"{c[t]:.2f}" for t in ("people", "area", "fixed", "volume")
            )
            txt(
                37,
                317 + i * 25,
                f"{k}    {value}     /     {p['count_basis']}    /    {p['fan_pa']:g} Pa per fan at {p['fan_efficiency']:.2%} total efficiency",
                9,
                ink,
            )
            txt(63, 328 + i * 25, p["source"], 8.5)
        prog = b["room_program"]
        txt(37, 478, prog["basis"].upper() + "    /    " + prog["source"], 10, ink)
        txt(
            37,
            501,
            "Min L/s covers every enabled hour including preconditioning. See the operating schedule for air and occupancy periods."
            if "operating_hours" in b["simulation"]
            else "Min L/s is the lowest simulated occupied flow. Scheduled people and ventilation are off outside the project occupied hours.",
            10,
        )
        txt(
            37,
            521,
            "Verify inlet and exhaust paths, controls, balance and measured delivery. No outdoor air is assigned to the recirculating heat pump.",
            10,
            rust,
            True,
        )


def verify_report(text, zones):
    body = " ".join(text.split())
    if TITLE not in body:
        raise ValueError("Missing occupied loads and outdoor air")
    for k, z in zones.items():
        if body.count(" ".join(fields(k, z["program"]))) != 1:
            raise ValueError("Outdoor air report row " + k)
