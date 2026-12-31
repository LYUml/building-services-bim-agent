"""Apply the brief's fixed COP to delivered heat while retaining the DX meters."""

import math
import numpy as np


def validate(s):
    if "electricity_basis" not in s:
        return
    rule = s["electricity_basis"]
    if (
        not isinstance(rule, dict)
        or set(rule) != {"method", "source", "heating_cop", "cooling_cop"}
        or rule["method"] != "constant_effective_cop"
        or not isinstance(rule["source"], str)
        or not rule["source"].isascii()
        or not rule["source"].isprintable()
        or not rule["source"].strip()
        or len(rule["source"]) > 125
        or any(
            type(v) not in (float, int) or not math.isfinite(v) or v <= 0
            for v in (rule["heating_cop"], rule["cooling_cop"])
        )
    ):
        raise ValueError(
            "Provide explicit positive effective COP values and their source"
        )


def service(thermal_heat, thermal_cool, heating_cop, cooling_cop, fans, resistance=0):
    """Fans and resistance electricity enter once, outside the compressor COP."""
    return thermal_cool / cooling_cop + thermal_heat / heating_cop + resistance + fans


def estimate(s, month, heat, cool, meters, hourly, *, names=None):
    from .hourly_meters import METERS
    from .radiant_model import PUMP

    validate(s)
    if names is None:
        names = METERS
    if names not in (METERS, [*METERS, PUMP]) or len(hourly) != len(names):
        raise ValueError("Unknown hourly HVAC end uses")
    pump = hourly[6] if PUMP in names else 0
    rule = s["electricity_basis"]
    if (
        heat.shape != (8760,)
        or cool.shape != (8760,)
        or not np.isfinite(heat).all()
        or not np.isfinite(cool).all()
        or np.any(heat < -1e-8)
        or np.any(cool < -1e-8)
    ):
        raise ValueError("Complete nonnegative hourly thermal input required")
    # Supply heat includes any trial hot water. Pump input stays outside COP.
    power = (
        service(heat, cool, rule["heating_cop"], rule["cooling_cop"], hourly[3]) + pump
    )
    effective = [
        power + hourly[4] + hourly[5],
        heat / rule["heating_cop"],
        cool / rule["cooling_cop"],
        *hourly[3:],
    ]
    if not np.isfinite(power).all():
        raise ValueError("Invalid electrical estimate")
    totals = {
        name: dict(
            kwh=float(h.sum()), monthly_kwh=np.bincount(month, weights=h)[1:].tolist()
        )
        for name, h in zip(names, effective, strict=True)
    }
    engine_hvac = np.sum(hourly[1:4], axis=0) + pump
    evidence = dict(
        electricity_basis=rule,
        hourly_hvac_kwh=power.tolist(),
        hvac_peak_hour_kw=float(power.max()),
        peak_hour_ending=int(power.argmax()) + 1,
        engine_electricity=dict(
            meters=meters,
            hvac_kwh=float(engine_hvac.sum()),
            hvac_peak_hour_kw=float(engine_hvac.max()),
            total_kwh=float(hourly[0].sum()),
            peak_hour_kw=float(hourly[0].max()),
        ),
    )
    return effective, totals, evidence


TITLE = "HVAC electricity and peak demand"
CASES = [
    ("base", "Proposed"),
    ("near_rating", "Near rating"),
    ("reference", "Reference"),
    ("alternative", "Lower SHGC"),
    ("initial", "Initial"),
]


def authority(rule):
    return f"Fixed heating COP {rule['heating_cop']:g}    /    Cooling COP {rule['cooling_cop']:g}"


def fields(label, case):
    engine = case["engine_electricity"]
    return [
        label,
        f"{case['hvac_kwh']:.2f}",
        f"{case['hvac_peak_hour_kw']:.3f}",
        str(case["peak_hour_ending"]),
        f"{engine['hvac_kwh']:.2f}",
        f"{engine['hvac_peak_hour_kw']:.3f}",
        f"{case['total_kwh']:.2f}",
        f"{engine['total_kwh']:.2f}",
    ]


def page_electricity(perf, page, row, txt, ink, rust):
    rule = perf["base"]["electricity_basis"]
    page(
        TITLE,
        "Fixed COP is the project comparison. The EnergyPlus DX model supplies hourly thermal duties and a separate electricity sensitivity.",
    )
    txt(38, 122, authority(rule), 12, ink, True)
    txt(38, 145, rule["source"], 10)
    xs = [41, 160, 260, 338, 415, 517, 598, 702]
    row(
        186,
        xs,
        [
            "Case",
            "Fixed kWh",
            "Peak kW",
            "Hour",
            "DX kWh",
            "Peak kW",
            "Site fixed",
            "Site DX",
        ],
        True,
    )
    for i, (mode, label) in enumerate(CASES):
        if perf.get(mode):
            row(212 + 24 * i, xs, fields(label, perf[mode]))
    txt(
        38,
        352,
        "Both peaks use coincident hourly mean HVAC power. Hour is the first fixed COP peak, counting from 1 January, hour ending 01:00.",
        10,
    )
    txt(
        38,
        378,
        "Site totals in kWh include lighting and equipment. HVAC includes room and balanced ventilation fans in both estimates.",
        10,
    )
    txt(
        38,
        404,
        "Hourly fixed electricity equals heating and cooling delivered divided by their respective COPs, plus fan electricity.",
        10,
    )
    txt(
        38,
        430,
        "The DX sensitivity retains the simulated compressor curves and auxiliary electricity. Fixed COP replaces the entire compressor allowance.",
        10,
    )
    txt(
        38,
        456,
        "No separate pump, supplemental resistance heater or active humidity control is modelled. Confirm the actual installation.",
        10,
        rust,
        True,
    )
    txt(
        38,
        487,
        "Compare alternatives on one basis. The difference between the two estimates does not measure an energy saving.",
        10,
        rust,
        True,
    )


def verify_report(text, report):
    body = " ".join(text.split())
    rule = report["base"]["electricity_basis"]
    if any(
        " ".join(s.split()) not in body
        for s in (TITLE, authority(rule), rule["source"])
    ):
        raise ValueError("Missing project electricity basis")
    for mode, label in CASES:
        case = report.get(mode)
        if case and (
            case["electricity_basis"] != rule
            or body.count(" ".join(fields(label, case))) != 1
        ):
            raise ValueError("Changed electricity comparison " + mode)
