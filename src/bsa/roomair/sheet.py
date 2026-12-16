"""Editable A1 plan, true site coordinates and read-back schedule."""

import math
import shapely as sh
from bsa.field.spaces import polygon
from . import duct_outlines
from .operation import governing


def source_note(m, services=False):
    if "ifc_sha256" in m:
        return (
            m["source"] + "    /    IFC    /    " + m["ifc_sha256"][:16],
            m["credit"],
        )
    return (
        m["source"]
        + "    /    Swiss Dwellings v3    /    Matthias Standfest et al., Archilyse AG    /    CC BY 4.0",
        "Derived survey sections    /    https://creativecommons.org/licenses/by/4.0/    /    Mechanical design assumptions subject to verification."
        if services
        else "Adapted survey and proposed HVAC    /    https://creativecommons.org/licenses/by/4.0/    /    Verify heights and grid north on site",
    )


def verify_ifc_text(export, sheet, model, level, services):
    """Read the reopened sheet in paper coordinates, including each room's own row."""
    import ezdxf

    records = ezdxf.readfile(export).modelspace().query("TEXT")
    x0, y0 = sheet["window"][:2]
    cells = {
        (
            round((t.dxf.insert.x - x0) / sheet["scale"], 2),
            round((t.dxf.insert.y - y0) / sheet["scale"], 2),
        ): t.dxf.text
        for t in records
    }
    header = "BUILDING" if services else "IFC SURVEY"
    if not all(s in cells.values() for s in source_note(model, services)) or not any(
        t.startswith(header) and model["building"] in t for t in cells.values()
    ):
        raise ValueError("Reopened IFC source labels")
    if not services:
        step = min(14, 145 / len(level["rooms"]))
        for i, room in enumerate(level["rooms"]):
            y = round(522 - step * (i + 1), 2)
            if (
                cells.get((524, y)) != room["key"]
                or cells.get((549, y)) != model["ifc_rooms"][room["id"]]["number"]
            ):
                raise ValueError("Reopened IFC room mapping " + room["key"])


def verify_duty(export, sheet, level, rows, items, annual):
    """Check plotted duties and branch geometry against the reopened equipment."""
    import ezdxf

    x0, y0 = sheet["window"][:2]
    scale = sheet["scale"]
    ms = ezdxf.readfile(export).modelspace()
    cells = [
        ((t.dxf.insert.x - x0) / scale, (t.dxf.insert.y - y0) / scale, t.dxf.text)
        for t in ms.query("TEXT")
    ]
    from bsa.split_system import indoor_height

    if "indoor_height" in annual and [
        s for x, y, s in cells if abs(x - 524) < 0.05 and abs(y - 131) < 0.05
    ] != [indoor_height.notice(annual, level["rooms"])]:
        raise ValueError("Reopened indoor installation note")
    by = {t["key"]: t for t in rows}
    step = min(14, 145 / len(level["rooms"]))
    for i, r in enumerate(level["rooms"], 1):
        k = r["key"]
        j = k[1:]
        row = by[k]
        zone = annual["base"]["zones"][r.get("zone_key", k)]
        timed = "operation" in annual["base"]
        fraction = zone["comfort"]["fraction"]
        flags = []
        height_failed = k in indoor_height.failed(annual)
        if timed:
            fraction, status = governing(zone)
        if height_failed or (timed and (status != "pass" or not row["geometry_screen"])):
            flags.append((802, "CHK"))
        supply = items["S" + j]
        device = items["U" + j]
        x, y, _ = supply["xyz"]
        values = [
            (
                522,
                [
                    (524, k),
                    (607, f"{r['net_area_m2']:.1f}"),
                    (633, str(round(row["cooling_w"]))),
                    (660, str(round(row["heating_w"]))),
                    (689, device["selection"].split(" / ")[0]),
                    (737, f"{supply['airflow'] / 3.6:g}"),
                    (758, f"{items['BS' + j]['mm']:g}"),
                    (791, f"{row['external_pa']:.1f}"),
                ],
            ),
            (
                320,
                [
                    (524, k),
                    (549, f"{row['t50_m']:.2f}"),
                    (581, f"{row['max_distance_m']:.2f}"),
                    (617, f"{100 * row['coverage']:.1f}%"),
                    (654, str(round(x * 1000))),
                    (691, str(round(y * 1000))),
                    (726, f"{device['xyz'][2]:+.3f}"),
                    (759, f"{100 * fraction:.1f}%"),
                    *flags,
                ],
            ),
        ]
        for top, expected in values:
            for u, label in expected:
                if [
                    s
                    for a, b, s in cells
                    if abs(u - a) < 0.05 and abs(top - i * step - b) < 0.05
                ] != [label]:
                    raise ValueError(
                        f"Reopened schedule {sheet['number']} at {k} column {u}"
                    )
    duct_outlines.verify(ms, [r["key"] for r in level["rooms"]], items, sheet["number"])


def verify_diffusers(export, sheet, level, items, services):
    """Compare every room with the actual RVT selection at its own sheet location."""
    import ezdxf

    if services:
        from bsa.split_system.terminals import verify_panel_notes
        verify_panel_notes(export,sheet,[r["key"] for r in level["rooms"]],items)

    x0, y0 = sheet["window"][:2]
    f = sheet["scale"]
    entries = [
        ((t.dxf.insert.x - x0) / f, (t.dxf.insert.y - y0) / f, t.dxf.text)
        for t in ezdxf.readfile(export).modelspace().query("TEXT")
    ]
    height = min(178.0, 406 / len(level["rooms"]))
    for i, r in enumerate(level["rooms"]):
        k = "S" + r["key"][1:]
        label = k + " " + items[k]["selection"]
        x, y = (400, 520 - height * i) if services else (524 + 49 * i, 362)
        found = [v for u, w, v in entries if abs(u - x) < 0.05 and abs(w - y) < 0.05]
        if found != [label]:
            raise ValueError("Reopened supply label " + k)


def drawing(m, lv, idx, rows, a, annual, coordination=None):
    from bsa.split_system import indoor_height

    els = [
        e
        for e in m["elements"]
        if e["floor"] == lv["id"]
        and e["kind"] in {"WALL", "WINDOW", "COLUMN", "DOOR", "ENTRANCE_DOOR"}
    ]
    xmin, ymin, xmax, ymax = sh.total_bounds([polygon(e) for e in els])
    split = a.get("services")
    programmed=any("program" in row for row in rows)
    pad = 2.6 if split else 0
    scale = next(
        f
        for f in (20, 25, 30, 40, 50, 60, 75, 100, 125, 150, 200, 250, 300, 400, 500)
        if (xmax - xmin + 2 * pad) * 1000 / f <= 460
        and (ymax - ymin + 2 * pad) * 1000 / f <= 380
    )
    f = scale / 1000
    x0 = (xmin + xmax) * 0.5 - 259 * f
    y0 = (ymin + ymax) * 0.5 - 312 * f

    def paper(x, y):
        return [round((x0 + x * f) * 1000, 5), round((y0 + y * f) * 1000, 5)]

    def world(x, y):
        return [round(x * 1000, 5), round(y * 1000, 5)]

    layers = {
        "A-WALL": (8, 25),
        "A-GLAZ": (4, 18),
        "A-DOOR": (9, 18),
        "H-SUPPLY": (5, 50),
        "H-RETURN": (30, 50),
        "H-UNIT": (7, 40),
        "H-THROW": (4, 13),
        "H-GRID": (8, 13),
        "H-NOTE": (7, 18),
        "H-DIM": (7, 18),
    }
    if split:
        layers.update(
            {
                "P-LIQUID": (1, 35),
                "P-GAS": (5, 40),
                "P-DRAIN": (3, 35),
                "H-OUTDOOR": (7, 50),
            }
        )
    doc = dict(
        schema="bsa.drawing-document/1",
        source=m["source"],
        units="mm",
        layers={k: dict(color=c, lineweight=w) for k, (c, w) in layers.items()},
        blocks={},
        entities=[],
        sheet=dict(
            paper="A1",
            scale=scale,
            title="MECHANICAL    /    ROOM AIR SYSTEMS",
            number=f"M-{idx + 1:03d}",
            typeface="sans",
            window=paper(0, 0) + paper(836, 588),
            reference_length=50 * scale,
        ),
    )

    def put(kind, layer, **data):
        doc["entities"].append(
            dict(
                id="R" + str(len(doc["entities"]) + 1),
                kind=kind,
                layer=layer,
                source=m["source"],
                classification="given" if layer.startswith("A-") else "design_target",
                **data,
            )
        )

    def line(x, y, u, v, ink="H-GRID"):
        put("line", ink, start=paper(x, y), end=paper(u, v))

    def text(x, y, value, h=3.35, bold=False):
        put(
            "text",
            "H-NOTE",
            insert=paper(x, y),
            text=str(value),
            height=h * scale,
            rotation=0,
            **({"emphasis": "bold"} if bold else {}),
        )

    for e in els:
        ink = {"WINDOW": "A-GLAZ", "DOOR": "A-DOOR", "ENTRANCE_DOOR": "A-DOOR"}.get(
            e["kind"], "A-WALL"
        )
        for p in sh.get_parts(polygon(e)):
            for g in (p.exterior, *p.interiors):
                put(
                    "polyline",
                    ink,
                    points=[world(*v) for v in list(g.coords)[:-1]],
                    closed=True,
                )

    def dim(x, y, u, v):
        put(
            "dimension",
            "H-DIM",
            p1=world(x, y),
            p2=world(u, v),
            distance=-16 * scale,
            text_height=3.45 * scale,
        )

    dim(xmin, ymin - pad, xmax, ymin - pad)
    dim(xmin - pad, ymax, xmin - pad, ymin)
    for y in [571, 534, 80, 47]:
        line(5, y, 831, y)
    line(513, 80, 513, 571)
    line(638, 5, 638, 47)
    header = "IFC SURVEY" if "ifc_sha256" in m else "SWISS DWELLINGS"
    text(336, 576, header + "     /     BUILDING " + str(m["building"]), 3.55, True)
    text(671, 576, "ROOM CONDITIONING     /     REVIEW", 3.4, True)
    title = m.get("ifc_floors", {}).get(lv["id"], f"Level {lv.get('source_level',idx + 1):02d}")
    if lv.get("sheet_part"):
        from bsa.split_system import sheet_sets
        title += sheet_sets.title(lv)
    text(15, 551, "01    Room layout    /    " + title, 8, True)
    text(
        15,
        539,
        f"Source floor {lv['id']}     /     Datum {lv['z']:+.3f} m     /     Coordinates and dimensions in mm     /     Scale  1 : {scale}     /     Supply and return at equal duty",
    )
    line(491, 501, 491, 519, "H-UNIT")
    line(488, 513, 491, 519, "H-UNIT")
    line(494, 513, 491, 519, "H-UNIT")
    text(489, 523, "N", 4, True)
    if annual.get("project_frame"):
        from .frame import note as frame_note

        text(15, 520, frame_note(annual["project_frame"]), 3.3)
    text(524, 551, "02    Selection and duty", 7.1, True)
    text(
        524,
        539,
        "Per circuit    /    Sector area and load share in W    /    Recirculation only    /    Comfort by room"
        if "circuit_map" in a
        else "Load in W thermal   /   Unit flow is recirculation   /   Separate balanced air assumed"
        if programmed
        else "Load in W thermal    /    One ducted indoor unit per room    /    No outdoor air credit",
    )
    index = {t["key"]: t for t in rows}
    labels = [
        (524, "ID"),
        (549, "IFC ROOM" if "ifc_rooms" in m else "USE"),
        (607, "m2"),
        (633, "COOL"),
        (660, "HEAT"),
        (689, "INDOOR"),
        (737, "L/s"),
        (758, "D mm"),
        (791, "ESP Pa"),
    ]
    for x, label in labels:
        text(x, 522, label, 3.3, True)
    step = min(14, 145 / max(1, len(lv["rooms"])))
    timed = "operation" in annual["base"]
    text(524, 347, "03    Distribution and comfort", 6.1, True)
    text(
        524,
        336,
        "Ceiling supply    /    T50 at 0.254 m/s    /    Lower occupied pass rate across both air speeds"
        if timed
        else "Ceiling supply    /    T50 at 0.254 m/s    /    Awake hours meeting both project targets",
    )
    for x, label in [
        (524, "ID"),
        (549, "T50 m"),
        (581, "FAR m"),
        (617, "COVER"),
        (654, "S X"),
        (691, "S Y"),
        (726, "CTR m"),
        (759, "PMV + PPD"),
        (802, "FLAG"),
    ]:
        text(x, 320, label, 3.25, True)
    anchors = {}
    if "control_study" in annual:
        from .control_report import schedule

        for x, y, setting in schedule(lv, annual):
            text(x, y, setting, 3.3 if y == 422 else 3.2, True)
    if programmed:
        from .program import label as outdoor_label
        from .program import plan_header

        text(524, 395, plan_header(annual), 3.3, True)
    for i, r in enumerate(lv["rooms"]):
        k = r["key"]
        t = index[k]
        j = k[1:]
        if split:
            name = "S" + j
            text(524 + 49 * i, 362, name + " " + a["nodes"][name]["selection"], 3.3, True)
        zone = annual["base"]["zones"][r.get("zone_key", k)]
        if programmed:
            text(
                524 + 49 * i,
                380,
                outdoor_label(k, zone["program"], r.get("zone_key")),
                3.2,
                True,
            )
        fraction, status = (
            governing(zone)
            if timed
            else (
                zone["comfort"]["fraction"],
                zone["comfort"]["status"],
            )
        )
        sx, sy, rx, ry = t["coords"]
        ctr = a["nodes"]["U" + j]["xyz"][2]
        flag = (
            "OK"
            if t["geometry_screen"] and status == "pass" and zone["unmet_pass"]
            and k not in indoor_height.failed(annual)
            else "CHK"
        )
        if (
            coordination
            and flag == "OK"
            and any(
                (
                    "U" + j in f["ids"]
                    or "R" + j in f["ids"]
                    or "S" + j in f["ids"]
                    or "BR" + j in f["ids"]
                    or "BS" + j in f["ids"]
                    or r["id"] in f["ids"]
                )
                for f in coordination["issues"]
            )
        ):
            flag = "BCF"
        y = 522 - step * (i + 1)
        line(524, y + 7, 820, y + 7)
        for (x, _), label in zip(
            labels,
            [
                k,
                m["ifc_rooms"][r["id"]]["number"]
                if "ifc_rooms" in m else zone.get("program",{}).get("use",r["kind"]).replace("_", " "),
                f"{r['net_area_m2']:.1f}",
                round(t["cooling_w"]),
                round(t["heating_w"]),
                t["indoor"],
                f"{t['q_lps']:g}",
                f"{t['diameter_mm']:g}",
                f"{t['external_pa']:.1f}",
            ],
            strict=True,
        ):
            text(x, y, label, 3.2, x == 524)
        y = 320 - step * (i + 1)
        line(524, y + 7, 820, y + 7)
        for x, label in [
            (524, k),
            (549, f"{t['t50_m']:.2f}"),
            (581, f"{t['max_distance_m']:.2f}"),
            (617, f"{100 * t['coverage']:.1f}%"),
            (654, round(sx * 1000)),
            (691, round(sy * 1000)),
            (726, f"{ctr:+.3f}"),
            (759, f"{100 * fraction:.1f}%"),
            (802, flag),
        ]:
            text(x, y, label, 3.28, x in (524, 802))
        ring = (
            sh.Point(sx, sy)
            .buffer(t["t50_m"], quad_segs=36)
            .boundary.intersection(polygon(r))
        )
        for part in sh.get_parts(ring):
            if part.length > 0.02:
                put(
                    "polyline",
                    "H-THROW",
                    points=[world(*p) for p in part.coords],
                    closed=False,
                )

        def device(x, y, length, width, ink, cross):
            an = math.atan2(sy - ry, sx - rx)
            u = math.cos(an)
            v = math.sin(an)
            pts = [
                world(
                    x + dx * length * u - dy * width * v,
                    y + dx * length * v + dy * width * u,
                )
                for dx, dy in [(-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)]
            ]
            put("polyline", ink, points=pts, closed=True)
            if cross:
                put("line", ink, start=pts[0], end=pts[2])
            if cross == 2:
                put("line", ink, start=pts[1], end=pts[3])

        if split:
            for prefix, layer in [("L", "P-LIQUID"), ("G", "P-GAS"), ("C", "P-DRAIN")]:
                e = split["pipes"][prefix + j]
                put(
                    "line",
                    layer,
                    start=world(*e["start"][:2]),
                    end=world(*e["end"][:2]),
                )
            for prefix in ("O", "T"):
                node = split["equipment"][prefix + j]
                x, y, z = node["xyz"]
                device(x, y, *node["size"][:2], "H-OUTDOOR", 0)
                if prefix == "O":
                    ax = x - (sx + rx) / 2
                    ay = y - (sy + ry) / 2
                    dist = math.hypot(ax, ay)
                    target_id = doc["entities"][-1]["id"]
                    h = max(2.55, min(3.25, 0.23 / f))
                    offset = max(0.85, 7 * f)
                    text(
                        (x + ax / dist * offset - x0) / f - 1.65 * h,
                        (y + ay / dist * offset - y0) / f - 0.5 * h,
                        "O" + j,
                        h,
                        True,
                    )
                    anchors[doc["entities"][-1]["id"]] = target_id
        for key, ink, n in [
            ("U", "H-UNIT", 0),
            ("S", "H-SUPPLY", 2),
            ("R", "H-RETURN", 1),
        ]:
            obj = a["nodes"][key + j]
            x, y, _ = obj["xyz"]
            if "diffuser" in obj:
                side = obj["diffuser"]["face_mm"] / 1000
                device(x, y, side, side, ink, n)
            else:
                device(x, y, *obj["size"][:2], ink, n)
            if n:
                duct = a["ducts"]["B" + key + j]
                p, q = duct["start"], duct["end"]
                device(
                    (p[0] + q[0]) / 2,
                    (p[1] + q[1]) / 2,
                    math.dist(p, q),
                    duct["mm"] * 0.001,
                    ink,
                    0,
                )
            else:
                target_id = doc["entities"][-1]["id"]
                h = min(3.25, 0.20 / f)
                if split and h < 2.4:
                    h = 2.55
                    ux, uy = (x - x0) / f, (y - y0) / f
                    tx, ty = ux - ax / dist * 13, uy - ay / dist * 13
                    text(tx - 1.65 * h, ty - 0.5 * h, k, h, True)
                else:
                    text((x - x0) / f - 1.65 * h, (y - y0) / f - 0.5 * h, k, h, True)
                if split:
                    anchors[doc["entities"][-1]["id"]] = target_id
    if "distribution" in annual:
        from bsa.split_system import distribution

        for x, y, value in distribution.cells(lv["rooms"], annual["distribution"]):
            text(x, y, value, 3.15, y == 219)
    line(513, 161, 831, 161)
    text(524, 144, "04    Checks before installation", 5.6, True)
    for i, note in enumerate(
        [
            indoor_height.notice(annual, lv["rooms"]),
            "Check noise, cooling drop, low speed throw and return short circuiting.",
            "CHK   Review design limits.     BCF   Open the linked coordination issue.",
            "See M-301 onwards for separate outdoor air and exhaust."
            if "balanced_ventilation" in a
            else "Confirm outdoor siting, drainage, refrigerant limits and existing ventilation.",
        ]
    ):
        text(524, 131 - i * 12, note, 3.56)
    if split:
        text(
            524,
            176,
            "Liquid / gas / drain     See M-%03d for service sections and setout."
            % (idx + 501),
            3.75,
            True,
        )
    from .zoned_control import plan_note

    if solar := plan_note(lv, annual):
        text(524, 85, solar, 3, True)
    text(16, 64, "PLAN KEY", 4.3, True)
    for x, title, ink in [
        (71, "Cross   /   Supply", "H-SUPPLY"),
        (197, "Slash   /   Return", "H-RETURN"),
        (328, "Zone   /   Unit envelope", "H-UNIT"),
        (
            496,
            "Arc   /   T50 in sector"
            if "circuit_map" in a
            else "Arc   /   T50 clipped to walls",
            "H-THROW",
        ),
        (688, "D   /   Duct diameter", "A-WALL"),
    ]:
        line(x, 65, x + 19, 65, ink)
        text(x + 24, 63, title, 3.7)
    source_label, note = source_note(m)
    text(15, 33, source_label, 3.55, True)
    text(116, 20, note, 3.15)
    text(
        116,
        10,
        "Equipment data and annual comparison assumptions are listed in the companion performance report.",
        3.15,
    )
    text(650, 31, f"HVAC    /    M-{idx + 1:03d}", 5.72, True)
    text(650, 17, "DESIGN REVIEW    /    ROOM SYSTEMS", 3.5, True)
    if split:
        from bsa.split_system.labels import place

        return place(doc, anchors)
    return doc
