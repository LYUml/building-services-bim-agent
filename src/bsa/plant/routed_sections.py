"""True-scale longitudinal sections through direct gravity connections.

Show only the service band. Surveyed room reference planes stop at the
host face. The wall continues above and below the displayed cut.
"""

import math
import ezdxf

from . import route_sheet_geometry
from .sheet_template import Page


def rows(plan, receipt):
    groups = sorted(plan.get("service_design", {}).get("groups", {}))
    for i, level in enumerate(plan["levels"]):
        for cut in sorted(level.get("air_openings", ()), key=lambda c: c["probe"]):
            if cut.get("pipe") != "C":
                continue
            tag = cut["duct"]
            pipe = plan["services"]["pipes"][tag]
            sender, receiver = pipe["a"], pipe["b"]
            live = receipt["services"]["items"][tag]
            a, b = live["start"], live["end"]
            run = math.dist(a[:2], b[:2])
            drop = a[2] - b[2]
            if run <= 0 or drop <= 0:
                raise ValueError("No continuous fall at " + tag)
            u, v = [(y - x) / run for x, y in zip(a[:2], b[:2])]
            centre = cut["centre_m"]
            station = sum(
                w * (y - x) for w, x, y in zip((u, v), a[:2], centre[:2], strict=True)
            )
            if not (
                cut["depth_m"] / 2 < station < run - cut["depth_m"] / 2
                and math.dist(
                    [
                        a[0] + u * station,
                        a[1] + v * station,
                        a[2] - drop * station / run,
                    ],
                    centre,
                )
                < 1e-5
            ):
                raise ValueError("Check drain centre in wall " + tag)
            node = plan["nodes"][sender]
            dest = plan["services"]["equipment"][receiver]
            angle = node.get("angle", 0)
            projection = abs(u * math.cos(angle) + v * math.sin(angle))
            if min(projection, abs(1 - projection)) > 1e-6:
                raise ValueError("Oblique drain face " + tag)
            axis = 0 if projection > 0.5 else 1
            width = node["size"][axis]
            z = receipt["items"][sender]["xyz"][2]
            height = node["size"][2]
            receive = dest["size"]
            rad = 0.0005 * live["od_mm"]
            jacket = pipe["insulation_mm"] / 1000
            lower = min(
                z - height / 2, b[2] - receive[2] / 2, centre[2] - cut["opening_m"] / 2
            )
            upper = max(
                z + height / 2, b[2] + receive[2] / 2, centre[2] + cut["opening_m"] / 2
            )
            yield dict(
                tag=tag,
                wall=cut["wall"],
                room=cut["room"],
                section=cut,
                index=i,
                sheet="M-" + str(501 + groups.index(sender)),
                sender=sender,
                receiver=receiver,
                width=width,
                height=height,
                z=z,
                receive=receive[axis],
                airbreak_h=receive[2],
                lower=lower,
                upper=upper,
                inlet=a[2],
                outlet=b[2],
                run=run,
                fall=drop,
                station=station,
                radius=rad,
                insulation=jacket,
            )


def sheets(plan, receipt):
    groups = {}
    for cut in rows(plan, receipt):
        groups.setdefault(cut["tag"], []).append(cut)
    batch = []
    for cuts in groups.values():
        cuts.sort(key=lambda r: r["station"])
        row = dict(cuts[-1])
        if len(cuts) > 1:
            row.update(
                crossings=cuts,
                lower=min(c["lower"] for c in cuts),
                upper=max(c["upper"] for c in cuts),
            )
        batch.append(row)
    for i in range(0, len(batch), 2):
        if i >= 198:
            raise ValueError("Split the drain sections by storey")
        group = batch[i : i + 2]
        scale = next(
            (
                s
                for s in (5, 10, 15, 20, 25, 40, 50, 75, 100, 125, 150, 200)
                if all(
                    1000 * (r["width"] + r["run"] + r["receive"]) / s <= 510
                    and 1000 * (r["upper"] - r["lower"]) / s <= 106
                    for r in group
                )
            ),
            None,
        )
        if not scale:
            raise ValueError("Check section scale")
        yield f"M-{301 + i // 2}", group, scale


def panel(page, row, top, plan):
    def box(a, b, x, y, layer):
        page.poly([(a, b), (x, b), (x, y), (a, y)], layer)

    s = 1000 / page.scale
    sender, receiver, tag = row["sender"], row["receiver"], row["tag"]
    elev = route_sheet_geometry.elevation
    level = plan["levels"][row["index"]]
    z0 = level["z"]
    unit = row["width"] * s
    end = row["receive"] * s
    span = row["run"] * s
    x0 = 287 + (unit - end - span) / 2
    x1 = x0 + span
    delta = row["fall"] * s
    datum = (row["lower"] + row["upper"]) / 2

    def z(value):
        return top - 107 + (value - datum) * s

    y0, y1 = z(row["inlet"]), z(row["outlet"])
    cut = row["section"]
    crossings = row.get("crossings", [row])
    label = f"Wall {row['wall']}    /    Room {row['room']}"
    if len(crossings) > 1:
        label = (
            "Passage    /    "
            + "    /    ".join(c["room"] + " to " + c["wall"] for c in crossings)
            + "    /    Exit wall scheduled"
        )
        if len(label) > 150:
            raise ValueError("Split the drain profile at " + tag)
    page.text(16, top - 12, tag + "    /    " + sender + " to " + receiver, 4.2, True)
    page.text(
        16,
        top - 24,
        f"Plan M-{101 + row['index']}    /    {row['sheet']}    /    {label}",
        3.5,
    )
    page.text(578, top - 12, "GRAVITY LINE    /    " + tag, 4.2, True)
    page.line(562, top, 562, top - 218)
    for crossing in crossings:
        section = crossing["section"]
        width = section["depth_m"] * s
        xw = x0 + crossing["station"] * s
        yc = z(section["centre_m"][2])
        gap = section["opening_m"] * s / 2
        left = xw - width / 2
        right = xw + width / 2
        for a, b in ((top - 174, yc - gap), (yc + gap, top - 40)):
            box(left, a, right, b, "A-WALL")
            for y in (a + 3, b - 3):
                if b - a > 13:
                    page.line(left, y - 2, right, y + 2, "A-WALL")
    box(
        x0 - unit,
        z(row["z"] - row["height"] / 2),
        x0,
        z(row["z"] + row["height"] / 2),
        "H-UNIT",
    )
    h = row["airbreak_h"] * s
    box(x1, y1 - h / 2, x1 + end, y1 + h / 2, "H-UNIT")
    factor = math.hypot(1, delta / span)
    for sign in (1, -1):
        d = sign * row["radius"] * factor * s
        page.line(x0, y0 + d, x1, y1 + d, "H-PIPE-C")
        if row["insulation"]:
            d += sign * row["insulation"] * factor * s
            page.line(x0, y0 + d, x1, y1 + d, "H-INSUL")
    page.line(x0, y0, x1, y1, "H-PIPE-AXIS")
    page.dim(x0, y0, x1, y1, -(min(y0, y1) - (top - 197)) / factor)
    page.line(14, top - 218, 822, top - 218)
    values = [
        ("Room level", elev(z0) + " m"),
        ("Inlet centre", elev(row["inlet"]) + " m"),
        ("Outlet centre", elev(row["outlet"]) + " m"),
        ("Horizontal run", f"{1000 * row['run']:.1f} mm"),
        ("Fall", f"{1000 * row['fall']:.1f} mm"),
        ("Gradient", f"{100 * delta / span:.3f}%"),
        (
            "Pipe OD / insulation",
            f"{2000 * row['radius']:g} / {1000 * row['insulation']:g} mm",
        ),
        ("Wall depth", f"{1000 * cut['depth_m']:.1f} mm"),
        ("Square opening", f"{1000 * cut['opening_m']:.1f} mm"),
        ("Opening centre", elev(cut["centre_m"][2]) + " m"),
        ("Below indoor unit", f"{1000 * (row['z'] - row['height'] / 2 - z0):.1f} mm"),
    ]
    for i, (name, value) in enumerate(values):
        y = top - 33 - 15 * i
        page.text(578, y, name, 3.5)
        page.text(726, y, value, 3.5, True)
        page.line(578, y - 4, 818, y - 4)
    page.text(578, top - 201, "Check trap and receiving connection on site.", 3.1)


def drawings(plan, receipt, cover):
    for name, group, scale in sheets(plan, receipt):
        meta = dict(
            cover,
            source="Gravity drainage",
            building="Condensate",
            plan_units="Sections in mm    /    Levels in m",
            credit="Section along pipe axis. Air break shown as a proposed envelope. Provide a trapped outlet and confirm downstream drainage.",
            plan_note="Service band only. Confirm structure, waterproofing, fire stopping and supports before drilling.",
        )
        page = Page(
            meta, name, "Condensate    /    Installation sections", scale, (0, 0)
        )
        for layer, color, weight in [
            ("H-PIPE-C", 3, 35),
            ("H-INSUL", 8, 18),
            ("H-PIPE-AXIS", 7, 13),
        ]:
            page.doc["layers"][layer] = dict(color=color, lineweight=weight)
        page.text(
            14,
            538,
            "Flow from left to right    /    Aligned dimension shows true pipe length    /    Proposed wall openings    /    Level datum from IFC",
            3.5,
        )
        for i, row in enumerate(group):
            panel(page, row, 512 - i * 226, plan)
        yield name, page.doc


def check(path):
    cad = ezdxf.readfile(path)
    axes = {
        tuple(v.dxf.start.vec2): tuple(v.dxf.end.vec2)
        for v in cad.modelspace().query('LINE[layer=="H-PIPE-AXIS"]')
    }
    if cad.units != 4 or not axes:
        raise ValueError("Missing drain axes on reopened section")
    for dim in cad.modelspace().query("DIMENSION"):
        start, end = dim.dxf.defpoint2.vec2, dim.dxf.defpoint3.vec2
        match = [
            k
            for k, v in axes.items()
            if math.dist(start, k) < 1e-4 and math.dist(end, v) < 1e-4
        ]
        if not (
            len(match) == 1
            and dim.dimtype in (0, 1)
            and dim.dxf.text in ("", None, "<>")
            and dim.override().get("dimlfac", 1) == 1
            and abs(math.dist(start, end) - dim.get_measurement()) < 1e-4
        ):
            raise ValueError("Check section dimension at the two pipe ports")
        del axes[match[0]]
    if axes:
        raise ValueError("Missing section dimension")
