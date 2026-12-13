"""Fixed-scale residential sheets through the BSA DWG author / reopen / plot API."""

import math
from shapely.geometry import Point
import shapely as sh
from . import spaces
from .model import branches


def drawing(model, brief, plan, index):
    u = plan["units"][index]
    unit, floor = str(u["unit"]), str(u["floor"])
    elements = spaces.parse(model)[floor]
    rooms = spaces.homes(elements)[unit]
    src = model.get("source", "Client building") + " / " + floor + " / " + unit
    layer = {
        "A-WALL": (8, 18),
        "A-OPEN": (9, 9),
        "H-SUPPLY": (5, 50),
        "H-EXTRACT": (30, 50),
        "H-WATER": (3, 50),
        "H-INTERFACE": (7, 60),
        "H-NOTE": (7, 18),
        "H-GRID": (8, 13),
        "H-DIM": (7, 18),
        "H-TRANSFER": (6, 35),
    }
    doc = dict(
        schema="bsa.drawing-document/1",
        source=src,
        units="mm",
        layers={k: dict(color=c, lineweight=w) for k, (c, w) in layer.items()},
        blocks={},
        entities=[],
    )
    footprint = sh.union_all([r["p"] for r in rooms])
    x0, y0, x1, y1 = footprint.bounds
    width, height = x1 - x0, y1 - y0
    scale = next(
        s
        for s in [25, 40, 50, 75, 100, 125, 150, 200, 250, 500]
        if width * 1000 / s <= 345 and height * 1000 / s <= 268
    )
    # Preserve the ventilation view at model coordinates. The water view is translated 408 paper mm.
    ox = (x0 + x1) * 500 - 211 * scale
    oy = (y0 + y1) * 500 - 359 * scale

    def pt(x, y):
        return [round(ox + x * scale, 5), round(oy + y * scale, 5)]

    def add(kind, layer="H-NOTE", **kw):
        doc["entities"].append(
            dict(
                id="M" + str(len(doc["entities"]) + 1),
                kind=kind,
                layer=layer,
                source=src,
                classification="given" if layer.startswith("A-") else "design_target",
                **kw,
            )
        )

    def text(x, y, s, h=3.4, bold=False):
        add(
            "text",
            insert=pt(x, y),
            text=str(s),
            height=h * scale,
            rotation=0,
            **({"emphasis": "bold"} if bold else {}),
        )

    def line(x, y, X, Y, layer="H-GRID"):
        add("line", layer, start=pt(x, y), end=pt(X, Y))

    ref = 50 * scale
    doc["sheet"] = dict(
        paper="A1",
        scale=scale,
        title=f"MECHANICAL    /    APARTMENT {unit}     +     LEVEL {floor}",
        number=f"M-{index + 1:03d}",
        typeface="sans",
        window=pt(0, 0) + pt(836, 588),
        reference_length=ref,
    )
    text(693, 576, "RESIDENTIAL    /    FEASIBILITY", 3.6, True)
    line(5, 569, 831, 569)
    text(14, 550, "01    Outdoor air & extract", 8, True)
    text(422, 550, "02    Coil water distribution", 8, True)
    text(
        14,
        537,
        "S    Outdoor supply      /      E    General extract      /      H    Interface",
        3.8,
    )
    text(
        422,
        537,
        "P    Paired flow and return at separate levels      /      H    Interface",
        3.8,
    )
    line(416, 54, 416, 569)
    line(5, 529, 831, 529)
    line(5, 193, 831, 193)
    records = [
        (r, mark) for owner, r, mark, *_ in branches(plan, brief, model) if owner is u
    ]
    data = {r["id"]: r for r in u["rooms"]}
    labels = {r["id"]: r["kind"].replace("_", " ") for r in rooms}

    def view(p, shift=0):
        return [(p[0] * 1000 - ox) / scale + shift, (p[1] * 1000 - oy) / scale]

    # Optional legacy proposals may have no measured XY or sized transfer provision.
    record = u.get("transfer")
    corrections = record.get("proposed_openings") if isinstance(record, dict) else None
    proposals = [
        c
        for c in (corrections if isinstance(corrections, list) else [])
        if isinstance(c, dict)
        and c.get("mark")
        and c.get("xy")
        and c.get("additional_free_cm2")
    ]
    for shift in [0, 408]:
        a, by = view([x0, y0], shift)
        c, ty = view([x1, y1], shift)
        clip = sh.box(x0 - 0.28, y0 - 0.28, x1 + 0.28, y1 + 0.28)
        context_ink = []
        for e in elements:
            if (
                e["category"] not in ("separator", "opening")
                or e["kind"] == "RAILING"
                or e["p"].distance(footprint) > 0.36
            ):
                continue
            for part in sh.get_parts(e["p"].intersection(clip)):
                if part.geom_type != "Polygon" or part.area < 0.0001:
                    continue
                context_ink.append(part)
                pts = [pt(*view(p, shift)) for p in part.exterior.coords[:-1]]
                add(
                    "polyline",
                    "A-OPEN" if e["category"] == "opening" else "A-WALL",
                    closed=True,
                    points=pts,
                )
        add(
            "dimension",
            "H-DIM",
            p1=pt(a, by),
            p2=pt(c, by),
            distance=-17 * scale,
            text_height=3.3 * scale,
        )
        add(
            "dimension",
            "H-DIM",
            p1=pt(a, ty),
            p2=pt(a, by),
            distance=-17 * scale,
            text_height=3.3 * scale,
        )
        text(shift + 396, 507, "N", 3.6, True)
        line(shift + 398, 489, shift + 398, 503, "H-NOTE")
        line(shift + 395, 497, shift + 398, 503, "H-NOTE")
        line(shift + 401, 497, shift + 398, 503, "H-NOTE")
        ink = sh.union_all(context_ink + [footprint.boundary])
        used = []
        callouts = []
        leaders = []
        paths = []
        for r, mark in records:
            k = r["service"]
            if bool(shift) != (k in ("F", "R")):
                continue
            layer = {"S": "H-SUPPLY", "E": "H-EXTRACT", "F": "H-WATER", "R": "H-WATER"}[
                k
            ]
            coords = [view(p, shift) for p in r["points"]]
            if k == "R" and any(
                x["service"] == "F"
                and x["room"] == r["room"]
                and x["points"] == r["points"]
                for x, _ in records
            ):
                continue
            add("polyline", layer, points=[pt(*v) for v in coords], closed=False)
            paths.append((coords[-1], mark if not shift else "P" + mark[1:], layer))
        if not shift:
            for proposal in proposals:
                paths.append((view(proposal["xy"]), proposal["mark"], "H-TRANSFER"))
        if u.get("hub"):
            hx, hy = view(u["hub"], shift)
            add("circle", "H-INTERFACE", center=pt(hx, hy), radius=0.41 * 1000)
            used.append((hx, hy))
            text(hx - 1.5, hy - 1.55, "H", 3.45, True)
        for (x, y), label, layer in paths:
            if label != "H":
                add("circle", layer, center=pt(x, y), radius=2.0 * scale)
                used.append((x, y))
            candidates = []
            for dx, dy in [
                (1, 1),
                (-1, 1),
                (1, -1),
                (-1, -1),
                (1, 0),
                (-1, 0),
                (0, 1),
                (0, -1),
                (0.5, 1),
                (-0.5, -1),
                (0.5, -1),
                (-0.5, 1),
            ]:
                for dist in [11, 15, 20, 28, 35, 44]:
                    X, Y = x + dx * dist, y + dy * dist
                    if not (shift + 16 < X < shift + 399 and 221 < Y < 513):
                        continue
                    if any(math.dist((X, Y), p) < 14 for p in used):
                        continue
                    if any(math.dist((X, Y), end) < 10 for end, _, _ in paths):
                        continue
                    # Avoid the architectural edges and route centre lines with a 6 mm text halo.
                    q = Point(
                        ((X - shift) * scale + ox) / 1000, (Y * scale + oy) / 1000
                    )
                    clearance = ink.distance(q) * 1000 / scale
                    leader = sh.LineString([(x, y), (X, Y)])
                    penalty = sum(120 for l in leaders if l.distance(Point(X, Y)) < 7)
                    penalty += sum(
                        130 for point in callouts if leader.distance(point) < 7
                    )
                    penalty += sum(30 for l in leaders if leader.crosses(l))
                    if abs(X - (a - 17)) < 9 or abs(Y - (by - 17)) < 9:
                        penalty += 90
                    routed = min(
                        (
                            sh.LineString(r["points"]).distance(q) * 1000 / scale
                            for r, _ in records
                            if bool(shift) == (r["service"] in ("F", "R"))
                        ),
                        default=100,
                    )
                    candidates.append(
                        (
                            dist
                            + max(0, 8 - clearance) * 22
                            + max(0, 7 - routed) * 22
                            + penalty,
                            X,
                            Y,
                        )
                    )
            _, X, Y = min(candidates, default=(0, x + 10, y + 10))
            used.append((X, Y))
            callouts.append(Point(X, Y))
            leaders.append(sh.LineString([(x, y), (X, Y)]))
            d = math.hypot(X - x, Y - y)
            line(x, y, X - (X - x) * 6.3 / d, Y - (Y - y) * 6.3 / d, layer)
            add("circle", layer, center=pt(X, Y), radius=6.3 * scale)
            text(X - (4.05 if len(label) > 1 else 1.45), Y - 1.5, label, 3.35, True)
    air = [(r, k) for r, k in records if r["service"] in ("S", "E")]
    water = [(r, "P" + k[1:]) for r, k in records if r["service"] == "F"]
    returns = {r["room"]: r for r, k in records if r["service"] == "R"}

    def table(x, items, columns, water_side=False):
        for col, name in columns:
            text(x + col, 168, name, 3.35, True)
        line(x, 164, x + 385, 164)
        step = min(10, 93 / max(len(items), 1))
        if step < 5:
            raise ValueError("Split a long dwelling schedule")
        for i, (row, mark) in enumerate(items):
            length = sh.LineString(row["points"]).length
            y = 164 - step * i - 0.72 * step
            if water_side:
                ret = returns.get(row["room"], {})
                room = data.get(row["room"], {})
                length += sh.LineString(ret["points"]).length if ret else 0
                values = [
                    mark,
                    labels[row["room"]],
                    room.get("fcu") or "REVIEW",
                    f"{row['flow']:.4f}",
                    str(row["bore_mm"]),
                    f"{length:.2f}",
                    f"{(row['pa'] + ret.get('pa', 0)) / 1000:.2f}",
                ]
            else:
                values = [
                    mark,
                    labels[row["room"]],
                    row["room"],
                    f"{row['flow']:.1f}",
                    str(row["bore_mm"]),
                    f"{length:.2f}",
                    f"{row['pa']:.1f}",
                ]
            for j, ((col, _), value) in enumerate(zip(columns, values)):
                text(x + col, y, value, min(3.65, step * 0.53), j == 0)
            line(x, y - 0.25 * step, x + 385, y - 0.25 * step)

    text(14, 181, "AIR    /    BRANCH DUTIES", 4.9, True)
    text(422, 181, "WATER    /    TWO-PIPE DUTIES", 4.9, True)
    table(
        14,
        air,
        [
            (0, "TAG"),
            (33, "SPACE"),
            (116, "ROOM ID"),
            (200, "m3/h"),
            (248, "ID mm"),
            (300, "RUN m"),
            (352, "Pa"),
        ],
    )
    table(
        422,
        water,
        [
            (0, "TAG"),
            (33, "SPACE"),
            (113, "RATING SCREEN"),
            (200, "L/s"),
            (248, "ID mm"),
            (300, "PAIR m"),
            (352, "kPa"),
        ],
        True,
    )
    total = sum(r["flow"] for r, _ in air if r["service"] == "S")
    extract = sum(r["flow"] for r, _ in air if r["service"] == "E")
    text(
        14,
        60,
        f"{u.get('hrv') or 'REVIEW'}   /   SUPPLY   {total:.1f} m3/h     /     EXTRACT   {extract:.1f} m3/h",
        4.1,
        True,
    )
    text(
        422,
        60,
        "COIL CONNECTIONS    /    Verify ratings, condensate, access and riser position.",
        3.75,
        True,
    )
    if proposals:
        cells = [
            "%s   %g cm2" % (t["mark"], t["additional_free_cm2"]) for t in proposals
        ]
        note = "TRANSFER    /    Verify free area    /    " + "      ".join(cells[:5])
        if len(cells) > 5:
            note += "    /    See schedule"
        text(342, 41, note, 3.15, True)
    line(5, 52, 831, 52)
    text(
        14,
        41,
        "Design intent only. Check wall penetrations, clear heights and transfer openings. Pressures exclude common allowances.",
        3.8,
    )
    text(
        14,
        30,
        "Basis    /    "
        + str(model["building"])
        + "    /    "
        + str(model.get("source", "project geometry"))
        + "    /    Adapted floor geometry",
        3.35,
    )
    text(
        14,
        22,
        "Dimensions in mm. Branch IDs indicate internal bore. Verify all openings before fabrication.",
        3.3,
    )
    text(300, 10, str(model.get("credit", "Client model")).split(" . ")[0][:115], 2.75)
    line(631, 5, 631, 52)
    text(643, 37, "BUILDING SERVICES    /    HVAC", 4.9, True)
    text(643, 24, "PROPOSED    +    REVIEW REQUIRED", 3.6, True)
    text(643, 12, "DWELLING   " + unit + "     /     FLOOR   " + floor, 3.5)
    return doc
