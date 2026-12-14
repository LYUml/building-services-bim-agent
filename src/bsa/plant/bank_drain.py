"""Design a straight outdoor gravity branch to a proposed local air break.

This is the packaged air handler's outlet downstream of its internal pan and
trap. A project must authorise the boundary, available tapping and clearance.
"""

from collections import Counter
import math

import shapely as sh

from . import bank_space, condensate

RECEIVER = (0.105, 0.13, 0.16)
SIZING = "All available cooling capacity as latent heat"
SCOPE = "Study connection after the unit trap. Confirm pressure seal, access, freeze protection and downstream waste on site."


def validate(cfg):
    fields = {
        "grade",
        "manning_n",
        "density_kg_m3",
        "tap_above_base_m",
        "receiver_access_m",
    }

    def positive(v):
        return type(v) in (int, float) and math.isfinite(v) and v > 0

    if (
        not isinstance(cfg, dict)
        or set(cfg) != fields | {"basis", "source", "runs_m", "boundary"}
        or cfg["basis"] not in ("assumption", "brief")
        or not isinstance(cfg["source"], str)
        or not cfg["source"].strip()
        or cfg["boundary"] != "trapped_outlet_to_proposed_air_break"
        or not all(positive(cfg[k]) for k in fields)
        or cfg["grade"] < condensate.MIN_GRADE
        or not isinstance(cfg["runs_m"], list)
        or not cfg["runs_m"]
        or not all(positive(x) for x in cfg["runs_m"])
    ):
        raise ValueError(
            "Specify gravity drain basis, trapped outlet, runs, slope and air break clearance"
        )


def capacity(kw, latent_heat, cfg, run, fall, bore_mm):
    if not all(
        math.isfinite(x) and x > 0 for x in (kw, latent_heat, run, fall, bore_mm)
    ):
        raise ValueError("Invalid condensate load or gravity branch")
    slope = fall / run
    if slope < max(cfg["grade"], condensate.MIN_GRADE) - 1e-8:
        raise ValueError("Condensate fall is below the design requirement")
    demand = kw * 3_600_000 / latent_heat * 1000 / cfg["density_kg_m3"]
    available = condensate.half_full_lph(bore_mm / 1000, slope, cfg["manning_n"])
    if available < demand:
        raise ValueError("Gravity branch cannot carry the full latent duty")
    return dict(
        sizing=SIZING,
        cooling_kw_th=kw,
        bore_mm=bore_mm,
        run_m=run,
        fall_mm=fall * 1000,
        grade=slope,
        duty_lph=demand,
        half_full_lph=available,
    )


def reserved(a, b, cfg):
    # A conservative rectangular sweep of the exposed pipe, receptor and
    # access zone. Include the actual occupied Z band rather than plan alone.
    x, y, z = b
    sign = 1 if y > a[1] else -1
    r = cfg["receiver_access_m"]
    if abs(y - a[1]) <= r:
        raise ValueError("No space for air-break access")
    end = y + sign * (RECEIVER[1] + r)
    w = RECEIVER[0] / 2 + r
    return (
        sh.box(x - w, min(a[1], end), x + w, max(a[1], end)),
        z - RECEIVER[2] / 2 - r,
        max(z + RECEIVER[2] / 2 + r, a[2] + 0.013),
    )


def candidate(node, sign, run, unit, latent, cfg):
    x, y, z = node["xyz"]
    width, depth, height = node["size"]
    offset = cfg["tap_above_base_m"]
    if not (
        0.026 <= offset <= height - 0.026 and width >= 0.052 and node["angle"] == 0
    ):
        raise ValueError("Check condensate connection at unit casing")
    start = [x, y + sign * depth / 2, z - height / 2 + offset]
    end = [x, start[1] + sign * run, start[2] - run * cfg["grade"]]
    bounds = reserved(start, end, cfg)
    hydraulics = capacity(unit["cooling_kw"], latent, cfg, run, start[2] - end[2], 20.0)
    return dict(start=start, end=end, sign=sign, **hydraulics), bounds


def routes(banks, b, obstacles):
    cfg = b["shared_air"]["condensate"]
    validate(cfg)
    units = {u["id"]: u for u in b["shared_air"]["units"]}
    solids = [c for bank in banks for c in bank_space.solids(bank["network"])]
    clearance = b["shared_air"]["clearance_m"]

    def conflict(bounds, others, source):
        poly, z, h = bounds
        for mark, shape, low, high in others:
            if (
                mark != source
                and max(z, low) < min(h, high) + clearance
                and poly.distance(shape) < clearance
            ):
                return mark
        return None

    options = {}
    rejected = Counter()
    for bank in banks:
        source = "AH" + bank["tag"]
        node = bank["network"]["nodes"][source]
        options[source] = []
        for length in sorted(set(cfg["runs_m"])):
            for sign in (1, -1):
                try:
                    item, bounds = candidate(
                        node,
                        sign,
                        length,
                        units[bank["unit"]],
                        b["loads"]["latent_heat"],
                        cfg,
                    )
                except ValueError as error:
                    rejected[source + " / " + str(error)] += 1
                    continue
                blocked = conflict(bounds, solids, source) or conflict(
                    bounds, obstacles, None
                )
                if blocked:
                    rejected[source + " / blocked by " + blocked] += 1
                else:
                    options[source].append((item, bounds))
        if not options[source]:
            raise ValueError(
                "No available condensate connection for "
                + source
                + " / "
                + next(k for k in rejected if k.startswith(source + " /"))
            )
    order = sorted(options, key=lambda k: (len(options[k]), k))

    def assign(index, used):
        if index == len(order):
            return {}
        source = order[index]
        for item, bounds in options[source]:
            other = conflict(bounds, used, None)
            if other:
                rejected[source + " / conflicts with " + other] += 1
                continue
            remaining = assign(index + 1, [*used, (source, *bounds)])
            if remaining is not None:
                remaining[source] = item
                return remaining
        return None

    selected = assign(0, [])
    if selected is None:
        raise ValueError("No simultaneous condensate and access layout")
    return dict(
        lines=dict(sorted(selected.items())),
        rejected=dict(rejected),
        scope=SCOPE,
        field_verified=False,
        basis=cfg["basis"],
        source=cfg["source"],
    )


def architecture(m):
    return [
        (el["id"], sh.from_wkt(el["wkt"]), el["z"], el["z"] + el["h"])
        for el in m["elements"]
    ]


def install(a, plan, b):
    from copy import deepcopy

    if "condensate" not in b["shared_air"]:
        if "condensate" in plan:
            raise ValueError("Unrequested condensate route")
        return a
    cfg = b["shared_air"]["condensate"]
    equipment = {}
    pipes = {}
    a["nodes"] = deepcopy(a["nodes"])
    lines = plan["condensate"]["lines"]
    if set(lines) != {"AH" + bank["tag"] for bank in plan["banks"]}:
        raise ValueError("Missing air handler condensate design")
    for tag, item in lines.items():
        start, end = item["start"], item["end"]
        sign = item["sign"]
        unit = a["nodes"][tag]
        loc = [v - x for v, x in zip(start, unit["xyz"], strict=True)]
        unit["pipe_ports"] = [["C", loc, [sign, -cfg["grade"]], 20.0]]
        target = "T" + tag
        half = RECEIVER[1] / 2
        equipment[target] = dict(
            kind="airbreak",
            size=list(RECEIVER),
            angle=0.0,
            xyz=[end[0], end[1] + sign * half, end[2]],
            floor=unit["floor"],
            selection="Proposed condensate air break",
            pipe_ports=[["C", [0, -sign * half, 0], [-sign, cfg["grade"]], 20.0]],
        )
        pipes["C" + tag] = dict(
            a=tag,
            b=target,
            floor=unit["floor"],
            start=start,
            end=end,
            nominal_mm=20.0,
            od_mm=26.0,
            service="C",
        )
    a["services"] = dict(equipment=equipment, pipes=pipes)
    return a


def review(a, plan, b, receipt):
    from bsa.split_system.audit import trace

    info = plan["condensate"]
    items = trace(a, receipt)
    lines = {}
    cfg = b["shared_air"]["condensate"]
    for source, line in info["lines"].items():
        pipe = items["C" + source]
        start, end = pipe["start"], pipe["end"]
        run = math.dist(start[:2], end[:2])
        check = capacity(
            line["cooling_kw_th"],
            b["loads"]["latent_heat"],
            cfg,
            run,
            start[2] - end[2],
            pipe["bore_mm"],
        )
        if any(
            abs(check[k] - line[k]) > 1e-5
            for k in ("run_m", "fall_mm", "duty_lph", "half_full_lph")
        ):
            raise ValueError("Reopened drain differs from design " + source)
        lines[source] = dict(
            **check, start=start, end=end, receiver="T" + source, pipe="C" + source
        )
    return dict(info, lines=lines)


def compare_annual(live, b):
    if "condensate" not in live:
        return
    units = live["annual"]["systems"]
    lines = live["condensate"]["lines"]
    if set(units) != set(lines):
        raise ValueError("Condensate simulation units differ")
    density = b["shared_air"]["condensate"]["density_kg_m3"]
    for mark, result in units.items():
        peak = result["peak_drain_kg_h"] * 1000 / density
        if not 0 <= peak <= lines[mark]["duty_lph"] + 1e-6:
            raise ValueError("Simulated condensate exceeds design " + mark)
        lines[mark].update(peak_lph=peak, annual_kg=result["drain_kg"])


def plot(page, lines):
    for src, item in lines.items():
        p = page.world(*item["start"][:2])
        q = page.world(*item["end"][:2])
        page.line(*p, *q, "H-UNIT")
        # The drawn box is the actual receptor envelope in plan.
        x, y = item["end"][:2]
        sign = math.copysign(1, y - item["start"][1])
        page.poly(
            [
                page.world(x + i * RECEIVER[0] / 2, y + j * sign * RECEIVER[1])
                for i, j in [(-1, 0), (1, 0), (1, 1), (-1, 1)]
            ],
            "H-UNIT",
        )
        page.text(q[0] + 2.2, (p[1] + q[1]) / 2 - 1.4, item["pipe"], 2.9, True)


def sheets(live):
    from functools import partial

    lines = list(live.get("condensate", {}).get("lines", {}))
    return {
        f"M-{502 + i // 12}": partial(sheet, index=i) for i in range(0, len(lines), 12)
    }


def sheet(m, level, measured, *, index):
    from .bank_sheet import Page

    lines = list(measured["condensate"]["lines"].items())[index : index + 12]
    width = max(v["run_m"] + 0.26 for _, v in lines)
    scale = next(
        (s for s in [5, 10, 15, 20, 25, 50, 75, 100] if width * 1000 / s < 310), None
    )
    if scale is None:
        raise ValueError("Check the proposed local air break distance")
    page = Page(
        m,
        "M-" + str(502 + index // 12),
        "01    Gravity condensate    /    Unit to air break",
        scale,
        (0, 0),
    )
    page.text(
        14,
        538,
        "Longitudinal section at true slope    /    Pipe centres in survey coordinates    /    M-101 for position",
        3.6,
    )
    page.line(370, 534, 370, 266)
    page.line(6, 267, 830, 267)
    name, detail = max(lines, key=lambda pair: pair[1]["duty_lph"])
    page.text(
        15, 509, "Section    /    " + name + "    /    " + detail["pipe"], 5.6, True
    )
    x, y = 52, 397
    u, v = x + 1000 * detail["run_m"] / scale, y - detail["fall_mm"] / scale
    page.line(x - 23, y + 46, x, y + 46, "H-UNIT")
    page.line(x, y + 46, x, y - 37, "H-UNIT")
    page.line(x - 23, y - 37, x, y - 37, "H-UNIT")
    for sign in (-1, 1):
        page.line(x, y + sign * 13 / scale, u, v + sign * 13 / scale, "H-UNIT")
    w, h = 130 / scale, 80 / scale
    page.poly([(u, v + h), (u + w, v + h), (u + w, v - h), (u, v - h)], "H-UNIT")
    page.dim(x, y + 2, u, y + 2, 27)
    page.text(x - 21, y + 54, name, 4, True)
    page.text(u - 6, v - h - 10, detail["receiver"], 3.6, True)
    page.text(
        15,
        323,
        f"Horizontal run {detail['run_m'] * 1000:.1f} mm    /    Fall {detail['fall_mm']:.1f} mm    /    Grade {detail['grade']:.2%}",
        4.2,
        True,
    )
    page.text(
        15,
        303,
        "DN20    /    20 mm bore    /    26 mm OD    /    PVC    /    Continuous fall to receptor",
        3.7,
    )
    page.text(
        15,
        283,
        "Trap within unit by supplier. Show receptor connection separately downstream.",
        3.5,
    )
    page.text(388, 509, "02    Installation conditions", 5.6, True)
    for i, t in enumerate(
        [
            "Pipe starts at a proposed trapped pan outlet. Verify the tapping with the unit supplier.",
            "Confirm trap depth at the actual fan pressure. Check isolation, cleaning and supports.",
            "Keep the receiving air break accessible. Provide a suitable downstream waste route.",
            "Confirm drainage, frost protection and platform loading before construction.",
            "Check duty assumes the full unit cooling rating is latent. This is a sizing bound.",
            "Capacity uses uniform half-full flow. Peak is the maximum simulated hourly average.",
            "A dash means that the annual simulation is unavailable.",
        ]
    ):
        page.text(388, 480 - i * 26, t, 3.8)
    page.text(14, 249, "03    Pipe and receptor register", 5.3, True)
    page.text(
        275,
        249,
        "Coordinates in mm    /    Inverts in m    /    Water quantities in L/h    /    Annual mass in kg",
        3.5,
    )
    rows = []
    for tag, v in lines:
        a, c = v["start"], v["end"]
        rows.append(
            [
                tag,
                v["pipe"],
                v["receiver"],
                f"{1000 * a[0]:.1f}",
                f"{1000 * a[1]:.1f}",
                f"{1000 * c[1]:.1f}",
                f"{a[2] - 0.01:.4f}",
                f"{c[2] - 0.01:.4f}",
                f"{1000 * v['run_m']:.1f}",
                f"{v['fall_mm']:.1f}",
                f"{v['grade']:.2%}",
                f"{v['duty_lph']:.2f}",
                f"{v['half_full_lph']:.2f}",
                *[f"{v[k]:.2f}" if k in v else "-" for k in ("peak_lph", "annual_kg")],
            ]
        )
    page.table(
        14,
        227,
        808,
        [2, 47, 94, 147, 208, 269, 325, 383, 442, 487, 534, 581, 638, 692, 746],
        [
            "UNIT",
            "PIPE",
            "RECEIVER",
            "X BOTH",
            "Y IN",
            "Y OUT",
            "INV IN",
            "INV OUT",
            "RUN",
            "FALL",
            "GRADE",
            "DUTY",
            "CAPACITY",
            "PEAK",
            "YEAR",
        ],
        rows,
    )
    return page.doc


def pages(live, page, text, row, checks):
    lines = live["condensate"]["lines"]
    for i in range(0, len(lines), 12):
        page(
            "Gravity condensate",
            "Local branches from assumed trapped pan outlets to proposed accessible air breaks. See M-502 onwards.",
        )
        cols = [40, 122, 212, 310, 397, 475, 572, 686]
        row(
            143,
            cols,
            [
                "Unit",
                "Receiver",
                "Run m",
                "Fall mm",
                "Grade",
                "Bound L/h",
                "Half-full L/h",
                "Peak L/h",
            ],
            True,
        )
        for j, (k, v) in enumerate(list(lines.items())[i : i + 12]):
            row(
                169 + 21 * j,
                cols,
                [
                    k,
                    v["receiver"],
                    f"{v['run_m']:.3f}",
                    f"{v['fall_mm']:.1f}",
                    f"{v['grade']:.2%}",
                    f"{v['duty_lph']:.2f}",
                    f"{v['half_full_lph']:.2f}",
                    f"{v['peak_lph']:.2f}" if "peak_lph" in v else "-",
                ],
            )
            checks.append(v["receiver"])
        text(
            36,
            440,
            "The bound assigns full unit cooling capacity to latent heat. Peak denotes a simulated hourly mean, when available.",
        )
        text(
            36,
            466,
            "DN20 PVC with 20 mm bore and 26 mm outside diameter. Capacity uses uniform half-full Manning flow.",
        )
        text(
            36,
            492,
            "Check the project brief for the assumed connection height, access zone, liquid density and roughness.",
        )
        text(36, 518, SCOPE, 10, True)
