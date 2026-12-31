"""Installation elevations for field AHUs with separate DX heat rejection."""

from functools import partial
from .sheet_template import Page


def sheets(live):
    from . import bank_exterior_sheet

    dx = live.get("heat_rejection", {})
    pairs = dx.get("pairs", {})
    return {
        **bank_exterior_sheet.sheets(dx),
        **{
            f"M-{701 + i // 4}": partial(plate, index=i)
            for i in range(0, len(pairs), 4)
        },
    }


def plate(m, level, measured, *, index):
    dx = measured["heat_rejection"]
    rows = list(dx["pairs"].items())[index : index + 4]
    handlers = {
        k: n
        for bank in measured["banks"]
        for k, n in bank["network"]["nodes"].items()
        if k in dx["pairs"]
    }
    width = max(v["inventory"]["external_m"] + v["unit"]["size"][1] for _, v in rows)
    height = max(max(v["unit"]["size"][2], handlers[k]["size"][2]) for k, v in rows)
    scale = next(
        (
            s
            for s in (25, 30, 40, 50, 60, 75, 100, 125, 150, 200)
            if width * 1000 / s < 302 and height * 1000 / s < 85
        ),
        None,
    )
    if not scale:
        raise ValueError("DX profile outside sheet range")
    page = Page(
        m,
        f"M-{701 + index // 4}",
        "01    Heat rejection    /    Reversible DX circuits",
        scale,
        (0, 0),
    )
    page.text(
        14,
        538,
        "External elevations from each AHU service face    /    Aligned tapping points assumed    /    Coordinates in IFC survey axes    /    G gas and L liquid",
        3.6,
    )
    page.line(418, 534, 418, 224)
    page.line(6, 379, 830, 379)
    page.line(6, 224, 830, 224)
    mm = 1000 / scale
    data = []
    for i, (tag, v) in enumerate(rows):
        x = 63 + 412 * (i % 2)
        y = 418 - 155 * (i // 2)
        unit = v["unit"]
        run = v["inventory"]["external_m"]
        a = x + mm * run
        b = a + mm * unit["size"][1]
        h = mm * unit["size"][2]
        row = handlers[tag]
        top = y + mm * row["size"][2]
        z = row["xyz"][2] - row["size"][2] / 2
        page.text(
            x - 45,
            y + 95,
            tag
            + "    /    "
            + v["outdoor"]
            + "    /    "
            + unit["model"]
            + "    /    "
            + ("Towards +Y" if v["sign"] > 0 else "Towards -Y"),
            5,
            True,
        )
        page.line(x - 28, top, x, top, "H-UNIT")
        page.line(x, top, x, y, "H-UNIT")
        page.line(x - 28, y, x, y, "H-UNIT")
        page.poly([(a, y), (b, y), (b, y + h), (a, y + h)], "H-UNIT")
        page.line(x - 41, y - 3, b + 12, y - 3)
        page.dim(x, y - 3, a, y - 3, -13)
        for key, label, ink in [("G", "Gas", "H-EXTRACT"), ("L", "Liquid", "H-SUPPLY")]:
            line = v["lines"][key]
            y1 = y + (line["start"][2] - z) * mm
            page.line(x, y1, a, y1, ink)
            d = 1 if key == "G" else -1
            size = line["od_mm"]
            page.text(
                x + 6,
                y1 + (2.8 if d > 0 else -6.0),
                f"{key}{tag}    {label}    OD {size:g}",
                3.2,
                True,
            )
        page.text(
            x - 41,
            y - 31,
            "Proposed service deck    /    Verify load bearing capacity, access and weather protection",
            3.3,
        )
        data.append(
            [
                tag,
                v["outdoor"],
                unit["model"],
                unit["valve"],
                *[f"{c * 1000:.1f}" for c in v["xyz"]],
                f"{run * 1000:.1f}",
                f"{v['lines']['G']['start'][2]:.4f}",
                f"{v['lines']['L']['start'][2]:.4f}",
                f"{unit['gas_mm']:g}",
                f"{unit['liquid_mm']:g}",
                f"{v['inventory']['additional_kg']:.1f}",
                str(unit["cooling_lwa"]),
            ]
        )
    page.text(
        14,
        200,
        "02    Outdoor unit centres in mm    /    ZG and ZL pipe centres in m    /    External length per line    /    Provisional charge increment in kg",
        4.6,
        True,
    )
    page.table(
        14,
        177,
        808,
        [2, 48, 105, 189, 259, 320, 375, 430, 484, 541, 597, 647, 695, 753],
        [
            "AHU",
            "OUTDOOR",
            "TYPE",
            "VALVE",
            "X",
            "Y",
            "Z",
            "RUN",
            "ZG",
            "ZL",
            "OD G",
            "OD L",
            "ADD",
            "LW dBA",
        ],
        data,
        14,
    )
    page.text(
        14,
        91,
        "Nominal sound power only    /    EKEACBVE and expansion valve within AHU    /    Straight pipes to assumed interfaces    /    See performance report for limitations.",
        3.5,
    )
    page.text(
        14,
        73,
        "Verify rating, connections, bends, insulation, supports, service space, defrost water, refrigerant safety and final charge before use.",
        3.5,
    )
    return page.doc


def pages(live, page, text, row, checks):
    dx = live["heat_rejection"]
    if "combined" in dx:
        from . import bank_exterior_sheet

        bank_exterior_sheet.pages(live, page, text, row, checks)
    receivers = dx["acoustics"]
    pairs = dx["pairs"]
    c = dx["assumptions"]
    for i in range(0, len(pairs), 8):
        page(
            "Outdoor heat rejection",
            "Paired R410A units. Thermal capacities in kW. See M-701 onwards for tapping points and elevations.",
        )
        cols = [40, 99, 199, 280, 354, 443, 526, 583, 646, 722]
        row(
            133,
            cols,
            [
                "Outdoor",
                "Series",
                "Valve",
                "Nom C/H",
                "Study C/H",
                "OD G/L",
                "Run m",
                "Add kg",
                "Total kg",
                "Lw dBA",
            ],
            True,
        )
        for j, (mark, v) in enumerate(list(pairs.items())[i : i + 8]):
            unit = v["unit"]
            inv = v["inventory"]

            def fmt(k):
                return "/".join(f"{x:g}" for x in unit[k])

            row(
                155 + 20 * j,
                cols,
                [
                    v["outdoor"],
                    unit["model"],
                    unit["valve"],
                    fmt("nominal_kw_th"),
                    fmt("solver_limits_kw_th"),
                    f"{unit['gas_mm']:g}/{unit['liquid_mm']:g}",
                    f"{inv['external_m']:.2f}",
                    f"{inv['additional_kg']:.1f}",
                    f"{inv['study_total_kg']:.1f}",
                    str(unit["cooling_lwa"]),
                ],
            )
            checks.extend([v["outdoor"], unit["model"]])
        text(
            36,
            329,
            "Study limits constrain the peak checks and hourly controls. Nominal ratings alone cannot establish performance at the design temperatures.",
        )
        text(
            36,
            350,
            f"Assumed maximum fractions of paired nominal capacities    Cooling {c['cooling_fraction']:.1%}    Heating {c['heating_fraction']:.1%}    /    Confirm part load, winter output and defrost.",
        )
        text(
            36,
            371,
            f"OD in mm. Run per external straight pipe. Allow {c['internal_liquid_m']:g} m internal liquid pipe. Confirm connections, internal routing, fittings and final charge.",
        )
        text(
            36,
            398,
            "Screening at the surveyed window centres    /    Simultaneous heat pumps",
            12,
            True,
        )
        text(
            36,
            422,
            f"Highest sum {receivers['peak_dba']:.2f} dBA at {receivers['critical']}    /    Project limit {receivers['limit_dba']:g} dBA    /    {len(receivers['windows'])} windows across all storeys",
        )
        text(
            36,
            443,
            "Nominal sound power, hemispherical spreading and no shielding. Check spectra, other plant, reflections, fresh air intakes and wind on site.",
        )
        text(
            36,
            464,
            f"Allow {c['clearance_m']:g} m around each condenser with open sky. Check deck access, supports, service lines, safety and frost drainage.",
        )
        text(
            36,
            497,
            "Daikin ERQ-AW1 specifications, 4PW51323-1B and 4P724517-1C. See performance.json for the source files, assumptions and receiver contributions.",
            9,
        )
        text(
            36,
            522,
            "For comparison only. Confirm the combination, controls, pressure, line set and design duty with the supplier before adoption.",
            10,
            True,
        )
        checks.append("Outdoor heat rejection")
        page(
            "Heating and reheat duty",
            "Reversible heat pumps serve the main coils. Separate electric heaters provide central reheat when the coils dehumidify.",
        )
        cols = [40, 109, 196, 294, 382, 480, 570, 663]
        row(
            136,
            cols,
            [
                "AHU",
                "Heat kW",
                "Reheat kW",
                "Peak kW",
                "Reheat kWh",
                "Flow m3/s",
                "Mass kg",
                "Change",
            ],
            True,
        )
        for j, (mark, v) in enumerate(list(pairs.items())[i : i + 8]):
            unit = v["unit"]
            summary = live.get("annual", {}).get("systems", {}).get(mark)
            row(
                159 + 20 * j,
                cols,
                [
                    mark,
                    f"{unit['solver_limits_kw_th'][1]:g}",
                    f"{unit['resistance_reheat_kw']:g}",
                    f"{summary['max_hourly_reheat_kw']:.3f}" if summary else "-",
                    f"{summary['resistance_reheat_kwh']:.2f}" if summary else "-",
                    f"{unit['cooling_m3s']:.3f}",
                    str(unit["mass_kg"]),
                    live.get("revision", {}).get("dx_effects", {}).get(mark, "-"),
                ],
            )
        text(
            36,
            345,
            "Heat is the assumed thermal heating limit. Reheat is an independent resistance heater inside the AHU envelope.",
        )
        text(
            36,
            370,
            "Peak is the largest simulated hourly mean input for this heater. Annual electricity includes this load at COP 1, separately from local heaters.",
        )
        text(
            36,
            395,
            "Flow is the nominal condenser cooling airflow. Mass is the outdoor unit alone. Confirm support loads and actual flow by survey.",
        )
        text(
            36,
            420,
            "The effective heat pump COP includes outdoor auxiliaries by assumption. Check electric feeds, heater interlocks and airflow proving.",
        )
        text(
            36,
            445,
            "Confirm the AHU pressure budget includes the reheat coil and all internal accessories. No commissioning or approval is implied.",
        )
        if "revision" in live and "peak_dba" in live["revision"]["previous"]:
            text(
                36,
                483,
                "Highest simultaneous heat pump level at a window    /    %.2f to %.2f dBA"
                % (live["revision"]["previous"]["peak_dba"], receivers["peak_dba"]),
                11,
                True,
            )
        checks.append("Heating and reheat duty")
        if "annual" in live:
            page(
                "Coil limits at short time steps",
                "Initial requests and duties in the reopened system. Values are maxima from EnergyPlus, in thermal kW.",
            )
            cols = [40, 135, 302, 464, 635]
            row(
                138,
                cols,
                ["Unit", "Cooling kW", "Heating kW", "Reheat kW", "Limited hours"],
                True,
            )
            original = live["comparison"]["attempts"]["original"].get("overload", {})
            for j, (mark, _) in enumerate(list(pairs.items())[i : i + 8]):
                actual = live["annual"]["systems"][mark]

                def display(key):
                    reading = actual["component_peaks"][key]
                    before = (
                        f"{original[mark][key]['kw']:.2f}" if mark in original else "-"
                    )
                    return f"{before} / {reading['kw']:.2f} / {reading['limit_kw']:.2f}"

                row(
                    165 + 20 * j,
                    cols,
                    [
                        mark,
                        *[display(k) for k in ("Cooling", "Heating", "Reheat")],
                        f"{actual['limited_h']:.3f}",
                    ],
                )
            text(
                36,
                351,
                "Each group shows the original request at a unit with an overload, the final simulated duty and the final equipment limit.",
            )
            text(
                36,
                380,
                "Limited hours are the duration of capped output during unoccupied operation. The room calculations use the resulting temperature and humidity.",
            )
            text(
                36,
                409,
                "An available coil bypass mixes untreated air with conditioned air when cooling is limited. Independent reheat stays within its assumed limit.",
            )
            text(
                36,
                438,
                "Occupied operation retains the full capacity test. Review warm-up, condensate and humidity transients before adopting the sequence.",
            )
            text(
                36,
                467,
                "Check the peak dates, intervention record and equipment marks in performance.json against the selected simulation files.",
            )
            checks.append("Coil limits at short time steps")
