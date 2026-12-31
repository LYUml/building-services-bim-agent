"""Daily local availability, occupancy and independent hourly HVAC checks."""

import numpy as np

from .occupancy_schedule import periods, validate_hours


def verify_clock(s, hour, awake, val, equal):
    validate_hours(s)
    on = np.isin(hour, s["operating_hours"])
    for name, expected in (("RUNNING", on), ("OCCUPIED", awake)):
        equal(val(name, "Schedule Value", ""), expected, name + " availability")
    return on


def verify_room(key, on, awake, times, val, equal):
    unit = key + " PTHP "
    for part, variable in (
        ("SUPPLY FAN", "Fan Electricity Energy"),
        ("HEATING COIL", "Heating Coil Heating Energy"),
        ("COOLING COIL", "Cooling Coil Total Cooling Energy"),
    ):
        energy = val(unit + part, variable)
        equal(energy[~on], 0, key + " outside operating hours " + part)
    low, high = times
    if min(low.min(), high.min()) < 0 or np.max(low + high) > 1.00001:
        raise ValueError("Invalid setpoint hours " + key)
    return dict(
        all_heating_h=float(low.sum()),
        all_cooling_h=float(high.sum()),
        unoccupied_on_unmet_h=float((low + high)[on & ~awake].sum()),
        off_unmet_h=float((low + high)[~on].sum()),
    )


def record(config, awake, on, meters):
    # Keep all end uses, including any compressor standby load, in annual totals.
    hvac = np.sum(meters[1:4], axis=0)
    if len(meters) == 7:
        hvac = hvac + meters[6]
    return dict(
        periods=periods(config),
        occupied_h=int(awake.sum()),
        available_h=int(on.sum()),
        off_h=int((~on).sum()),
        occupied_kwh=float(hvac[awake].sum()),
        unoccupied_on_kwh=float(hvac[on & ~awake].sum()),
        off_kwh=float(hvac[~on].sum()),
    )


TITLE = "Operating schedule and unmet hours"


def governing(zone):
    """The scheduled study requires both comfort cases and the occupied time limit."""
    trials = zone["comfort"], zone["sensitivity"]
    statuses = [v["status"] for v in trials]
    status = "pass"
    if not zone["unmet_pass"] or "fail" in statuses:
        status = "fail"
    elif statuses != ["pass", "pass"]:
        status = "review"
    return min(v["fraction"] for v in trials), status


def check_receipt(info, base, rows):
    from bsa.split_system import indoor_height

    failed = {r["key"] for r in rows if not r["geometry_screen"]}
    failed.update(indoor_height.failed(info))
    uncertain = set()
    for key, zone in base["zones"].items():
        _, status = governing(zone)
        if status == "fail":
            failed.add(key)
        if status == "review":
            uncertain.add(key)
    if sorted(failed) != info["checks_failed"] or not uncertain.issubset(
        info["comfort_review"]
    ):
        raise ValueError("Reopened comfort or unmet hours differ from issued checks")


def lines(base):
    t = base["operation"]
    p = t["periods"]
    return [
        f"Air systems    {p['air']} local    /    Available {t['available_h']} h    /    Off {t['off_h']} h",
        f"People    {p['people']} local    /    Occupied {t['occupied_h']} h",
        f"HVAC electricity    Occupied {t['occupied_kwh']:.2f} kWh    /    Other enabled hours {t['unoccupied_on_kwh']:.2f} kWh    /    Off {t['off_kwh']:.2f} kWh",
    ]


def fields(k, z):
    duty = z["availability"]
    return [
        k,
        f"{z['unmet_heating_h']:.2f}",
        f"{z['unmet_cooling_h']:.2f}",
        "Pass" if z["unmet_pass"] else "Fail",
        f"{duty['unoccupied_on_unmet_h']:.2f}",
        f"{duty['off_unmet_h']:.2f}",
        f"{duty['all_heating_h']:.2f}",
        f"{duty['all_cooling_h']:.2f}",
    ]


def pages(base, s, page, row, txt, ink, rust):
    keys = sorted(base["zones"])
    for start in range(0, len(keys), 12):
        page(
            TITLE,
            "Daily local standard time, start inclusive and end exclusive. The heat pump cycles on demand. Outdoor ventilation runs while enabled.",
        )
        for i, line in enumerate(lines(base)):
            txt(38, 115 + i * 20, line, 10, ink, True)
        xs = [40, 121, 219, 317, 401, 519, 609, 710]
        row(
            191,
            xs,
            [
                "Room",
                "Occ heat",
                "Occ cool",
                "Limit",
                "Other on",
                "Off",
                "All heat",
                "All cool",
            ],
            True,
        )
        for i, key in enumerate(keys[start : start + 12]):
            row(215 + i * 18, xs, fields(key, base["zones"][key]))
        txt(
            38,
            447,
            f"Limit applies to occupied heating plus cooling deviations, up to {s['unmet_h_limit']:g} h per room. Comfort is checked separately.",
            10,
            ink,
            True,
        )
        txt(
            38,
            470,
            "Other on covers unoccupied enabled hours. Off covers disabled hours. Both show combined heating and cooling deviations for diagnosis.",
            10,
        )
        txt(
            38,
            493,
            "All heat and all cool include every hour of the year. Fan and coil thermal outputs were checked for shutdown against hourly results.",
            10,
        )
        txt(
            38,
            516,
            "Availability and flows are modelled. Confirm plant timers, ventilation, commissioning data and local air movement on site.",
            10,
            rust,
            True,
        )


def verify_report(text, base):
    body = " ".join(text.split())
    if any(" ".join(s.split()) not in body for s in [TITLE, *lines(base)]):
        raise ValueError("Missing operating schedule in performance report")
    for k, z in base["zones"].items():
        if body.count(" ".join(fields(k, z))) != 1:
            raise ValueError("Stale unmet hours on performance report " + k)
