"""Reduced fan checks at the reopened terminal. Preserve the H balancing resistance."""

from bsa.air_coverage import coverage

from . import reach

TITLE = "Low fan setting on the installed circuit"


def assess(p, points, source, air, b):
    values = air["low_fan"]
    limits = b["limits"]
    for key in ("clean", "loaded"):
        point = values[key]
        if point is None:
            continue
        point["coverage"] = coverage(
            p, points, source, [point["t50_m"]], stable=True
        )[0]
        point["reach_review"] = point["coverage"] < limits["minimum_coverage"]


def status(values):
    if any(values[k] is None for k in ("clean", "loaded")):
        return "Outside"
    if any(values[k]["reach_review"] for k in ("clean", "loaded")):
        return "Check"
    return "Model"


def display(operating, key):
    if operating is None:
        return "-"
    if key == "coverage":
        return f"{100 * operating[key]:.1f}%"
    return format(operating[key], ".1f" if key == "lps" else ".2f")


def sheet_value(air):
    point = air["low_fan"]["loaded"]
    return display(point, "lps") if point is not None else "Check"


def fields(tag, values):
    return [
        tag,
        *[
            display(values[mode], key)
            for mode in ("clean", "loaded")
            for key in ("lps", "fan_pa", "t50_m", "coverage")
        ],
        status(values),
    ]


def pages(rooms, b, page, row, txt, ink, rust):
    ordered = sorted(rooms)
    for i in range(0, len(rooms), 12):
        page(
            TITLE,
            "L curve at the reopened supply and return spacing. Flow in L/s, external pressure in Pa and isothermal T50 in m.",
        )
        cols = [41, 111, 192, 263, 341, 422, 501, 572, 647, 725]
        row(
            124,
            cols,
            [
                "Room",
                "Clean L/s",
                "Pa",
                "T50",
                "Cover",
                "Filter L/s",
                "Pa",
                "T50",
                "Cover",
                "Result",
            ],
            True,
        )
        for j, k in enumerate(ordered[i : i + 12]):
            row(148 + 18 * j, cols, fields(k, rooms[k]["air"]["low_fan"]))
        for j, note in enumerate(
            [
                f"Both L operating points retain H balancing resistance. The filter scenario adds {b['split']['filter_allowance_pa']:g} Pa at design flow and scales with flow squared.",
                f"Check flags coverage below {100 * b['limits']['minimum_coverage']:g}% in either case at the reopened position. Outside indicates no intersection within the supported curves.",
                "The design setting is H. Confirm L operation, control settings, air volume and occupied air speed on site. Medium and SL settings are not inferred.",
                "Low-speed reach uses the L network and rated sensitivities at all three set-outs for selection."
                if reach.use_network(b)
                else "These L intersections are diagnostic only. The original selection and annual simulation are unchanged.",
                "Daikin 3D081327C, 3D085960C and 3D081329C     /     Sky Air ECPEN26-100 pp. 165-166     /     Pressure curves interpolated at 5 L/s spacing.",
                "For 3D081329C, page 166 and the FDXM-F9 specification use cubic metres per minute. The separate drawing has a conflicting hourly label.",
                "A modelled intersection and plan coverage cannot establish field delivery, minimum ventilation or comfort.",
            ]
        ):
            txt(37, 394 + j * 20, note, 10, rust if j in (2, 6) else ink)


def verify_report(text, rooms):
    body = " ".join(text.split())
    if TITLE not in body:
        raise ValueError("Missing low fan page")
    for key, v in rooms.items():
        if " ".join(fields(key, v["air"]["low_fan"])) not in body:
            raise ValueError("Low fan row " + key)


def verify_sheet(export, sheet, level, rooms):
    import ezdxf

    x0, y0 = sheet["window"][:2]
    scale = sheet["scale"]
    texts = [
        ((e.dxf.insert.x - x0) / scale, (e.dxf.insert.y - y0) / scale, e.dxf.text)
        for e in ezdxf.readfile(export).modelspace().query("TEXT")
    ]
    for i, r in enumerate([None, *level["rooms"]]):
        wanted = "L filt L/s" if not i else sheet_value(rooms[r["key"]]["air"])
        if [
            s
            for x, y, s in texts
            if abs(x - 748) < 0.05 and abs(y - (372 - 16 * i)) < 0.05
        ] != [wanted]:
            raise ValueError("Reopened low fan column " + str(i))
