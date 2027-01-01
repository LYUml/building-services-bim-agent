"""External plant plans tied to physical pipe ends and gravity duty."""

import math
import ezdxf
import shapely as sh

from . import bank_annotation, routed_piping, route_sheet_geometry
from .sheet_template import Page
from .routed_context import bodies

TYPES = {"L": "Liquid", "G": "Gas", "C": "Condensate"}
INK = {"L": (5, 35), "G": (30, 50), "C": (3, 40)}


def sheets(plan):
    groups = plan["service_design"]["groups"]
    if len(groups) > 99:
        raise ValueError("Split the external plant detail set")
    for i, tag in enumerate(sorted(groups)):
        yield (
            "M-" + str(501 + i),
            tag,
            {k: p for k, p in plan["services"]["pipes"].items() if p["a"] == tag},
        )


def check(plan, receipt, name, path):
    pipes = next(pipes for ident, _, pipes in sheets(plan) if name == ident)
    items = receipt["services"]["items"]
    doc = ezdxf.readfile(path)
    # Check even the undimensioned lines against the reopened service and
    # full model-space centreline. The grade is checked in the native model.
    lines = [
        e for e in doc.modelspace().query("LINE") if e.dxf.layer.startswith("H-PIPE-")
    ]
    if len(lines) != len(pipes):
        raise ValueError("Missing or extra pipe centreline on " + name)
    for mark, line in pipes.items():
        run = items[mark]
        a, b = ([u * 1000 for u in run[k][:2]] for k in ("start", "end"))
        matches = [
            e
            for e in lines
            if e.dxf.layer == "H-PIPE-" + line["service"]
            and math.dist(e.dxf.start.vec2, a) < 0.01
            and math.dist(e.dxf.end.vec2, b) < 0.01
        ]
        if len(matches) != 1:
            raise ValueError("Reopened pipe centreline " + mark)
        lines.remove(matches[0])
    return route_sheet_geometry.check_pairs(doc, pipes, items, projected=True)


def drawings(plan, receipt):
    items = receipt["services"]["items"]
    checks = routed_piping.evaluate(plan, items, receipt.get("items"))
    for name, tag, pipes in sheets(plan):
        plant = plan["nodes"][tag]
        unit_marks = sorted({r["b"] for r in pipes.values()})
        units = {k: plan["services"]["equipment"][k] for k in unit_marks}
        units[tag] = plant
        shapes = {k: p for k, p, _, _ in bodies(dict(nodes=units, ducts={}))}
        clearance = {
            k: shapes[k].buffer(units[k]["access_m"], join_style="mitre")
            for k in unit_marks
        }
        x, y, u, v = sh.total_bounds([*shapes.values(), *clearance.values()])
        scale = next(
            (
                s
                for s in (5, 10, 15, 20, 25, 40, 50, 75, 100, 125, 150, 200)
                if (u - x) * 1000 / s <= 700 and (v - y) * 1000 / s <= 286
            ),
            None,
        )
        if not scale:
            raise ValueError("Split external plant detail at " + tag)
        meta = dict(
            route_sheet_geometry.cover(plan),
            building="External plant",
            ifc_scope=dict(
                storey=plan["storey_names"][plan["storeys"][plant["floor"]]]
            ),
            source="Plant connections",
            plan_units="Plan in mm    /    Elevation in m",
            credit="Study envelopes. Confirm actual connection points, pipe selection, service clearances and supports.",
            plan_note="Check outdoor air paths, refrigerant charge, trap, air break and downstream drainage on site.",
        )
        page = Page(
            meta,
            name,
            "Plant connections    /    " + tag,
            scale,
            [500 * (x + u) - 418 * scale, 500 * (y + v) - 350 * scale],
        )
        for key, (color, weight) in INK.items():
            page.doc["layers"]["H-PIPE-" + key] = dict(color=color, lineweight=weight)
        page.text(
            14,
            538,
            "SURVEY XY    /    Plan dimensions between connection faces    /    Pale outlines show service access reservations",
            3.5,
        )
        anchors = {}
        # The extension lines can run along a cabinet face. Reserve the
        # interior while allowing the extension to touch its own connector.
        inside = []
        for k, p in shapes.items():
            inside.append(
                sh.Polygon([page.world(*v) for v in p.exterior.coords]).buffer(-0.35)
            )
            cx, cy = page.world(*units[k]["xyz"][:2])
            if 1000 * min(units[k]["size"][:2]) / scale >= max(8, 3 * len(k) + 3):
                page.text(cx - 1.25 * len(k), cy - 1.5, k, 3, True)
            else:
                anchors[k] = (cx, cy)
        rows = []
        pairs = {}
        for mark, record in sorted(pipes.items()):
            line = items[mark]
            code = record["service"]
            a, b = [page.world(*line[k][:2]) for k in ("start", "end")]
            page.line(*a, *b, "H-PIPE-" + code)
            pairs[mark] = (a, b)
            anchors[mark] = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            z0, z1 = line["start"][2], line["end"][2]
            rows.append(
                [
                    mark,
                    TYPES[code],
                    record["b"],
                    f"{line['nominal_mm']:.2f}",
                    f"{line['od_mm']:.2f}",
                    f"{line['bore_mm']:.2f}",
                    f"{record['insulation_mm']:g}",
                    f"{math.dist(line['start'][:2], line['end'][:2]):.3f}",
                    f"{math.dist(line['start'], line['end']):.3f}",
                    route_sheet_geometry.elevation(z0),
                    route_sheet_geometry.elevation(z1),
                    f"{(z0 - z1) * 1000:.1f}",
                ]
            )
        frame = (14, 176, 822, 526)
        outlines = [
            sh.LineString([page.world(*v) for v in p.exterior.coords])
            for p in clearance.values()
        ]
        offsets = {
            k: 2.5 + 500 * max(units[k]["size"][:2]) / scale if k in units else 3.5
            for k in anchors
        }
        labels = {k: [k] for k in anchors}
        outlined = False
        try:
            tags = bank_annotation.tags(
                page,
                anchors,
                frame,
                inside + outlines,
                offsets=offsets,
                captions=labels,
                line_targets=pairs,
            )
        except ValueError:
            for p in shapes.values():
                route_sheet_geometry.envelope(page, p, "H-UNIT")
            tags = bank_annotation.leaders(
                page,
                anchors,
                frame,
                outlines,
                [],
                offsets=offsets,
                captions=labels,
                line_targets=pairs,
            )
            outlined = True
        reserved = []
        for a, b in sorted(pairs.values(), key=lambda p: -math.dist(*p)):
            if math.dist(a, b) < 20:
                continue
            try:
                reserved.extend(
                    bank_annotation.dimensions(
                        page,
                        [(a, b)],
                        frame,
                        oblique=True,
                        reserved=reserved + inside + tags,
                    )
                )
            except ValueError:
                continue
        if not reserved:
            raise ValueError("Check service dimension clearance at " + tag)
        if not outlined:
            for p in shapes.values():
                route_sheet_geometry.envelope(page, p, "H-UNIT")
        for p in clearance.values():
            route_sheet_geometry.envelope(page, p, "A-OPEN")
        page.text(
            14,
            153,
            "PIPE REGISTER    /    Reopened dimensions    /    Horizontal run and actual length in m    /    Section and insulation in mm",
            4,
            True,
        )
        page.table(
            14,
            134,
            808,
            [0, 110, 184, 294, 350, 400, 452, 503, 569, 637, 699, 763],
            [
                "Mark",
                "Service",
                "To",
                "Nom.",
                "OD",
                "Bore",
                "Insul.",
                "Run m",
                "Length m",
                "Start m",
                "End m",
                "Fall mm",
            ],
            rows,
        )
        for i, k in enumerate(unit_marks):
            spec = plan["service_design"]["groups"][tag][
                plan["service_design"]["selected"][k]["kind"]
            ]
            note = f"{k}    /    {spec['basis'].upper()}    /    "
            if "C" in spec:
                p = checks[k]
                if "coil_lph" in p:
                    note += f"Coil {p['coil_lph']:.2f} L/h at {p['supply_m3h']:.1f} m3/h    /    "
                note += f"Grade {100 * p['grade']:.2f}%    /    Full latent duty {p['duty_lph']:.1f} L/h    /    Half-full capacity {p['half_full_lph']:.1f} L/h"
            else:
                note += f"Each line {spec['minimum_m']:g} to {spec['maximum_m']:g} m    /    Combined copper length {checks[k]['total_m']:.3f} m"
                for key, rec in plan.get("room_layout", {}).get("issued", {}).items():
                    if tag != rec["unit"] or "reselection" not in plan["room_layout"][
                        "brief"
                    ].get("plant", {}).get(key, {}):
                        continue
                    ratings = rec["plant"]["ratings"]
                    note += f"    /    {spec['selection']}    /    Net cooling {ratings['cooling_w']:g} W    /    Heating {ratings['heating_w']:g} W"
            page.text(
                14,
                76 - 13 * i,
                note + f"    /    Access {spec['access_m'] * 1000:g} mm",
                3.6,
            )
        yield name, page.doc
