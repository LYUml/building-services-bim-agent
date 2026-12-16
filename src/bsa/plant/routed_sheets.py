"""Plans and branch registers from reopened quantities in survey coordinates."""

import math
import ezdxf
import shapely as sh

from . import bank_annotation, bank_sheet, ceiling_reserve
from .air_tables import terminal_branches
from .bank_schematic import arrow
from .routed_context import bodies


def elevation(value):
    """Remove floating point noise from feet conversion before printing mm precision."""
    return f"{round(value, 9):+.3f}"


def cover(plan, register=False):
    return dict(
        source="Air distribution"
        + ("    /    IFC    " + plan["ifc_sha256"][:16] if register else ""),
        ifc_sha256=plan["ifc_sha256"],
        credit=(
            "Paired wall cuts marked X on plan. Keep clear. Confirm fire separation. No air transfer assumed."
            if plan.get("reserved_openings")
            else "Rooms from wall sections. Check assumed uses, access, soffits and openings."
            if plan.get("room_cells")
            else "Proposed air circuits. Confirm plant, service access, openings and structural approval."
        ),
        label="HVAC    /    DUCTWORK",
        building="Air distribution",
        **(
            dict(
                plan_note="For room soffits, restricted zones and governing service clearances see ceiling schedule M-801 onwards."
            )
            if plan.get("ceiling_reserves")
            else {}
        ),
        ifc_scope=dict(storey="Branch coordination"),
        units="Air in m3/h    /    Diameter in mm",
    )


def envelope(page, shape, layer):
    for p in sh.get_parts(shape):
        if not isinstance(p, sh.Polygon) or p.area < 1e-6:
            continue
        for loop in (p.exterior, *p.interiors):
            page.poly([page.world(x, y) for x, y in list(loop.coords)[:-1]], layer)


def floor_parts(plan, index):
    nodes = {k: n for k, n in plan["nodes"].items() if n["floor"] == index}
    ducts = {
        k: r for k, r in plan["ducts"].items() if r["a"] in nodes or r["b"] in nodes
    }
    return nodes, ducts


def check_marks(doc, path, *, layers=None):
    """Check native leader lines and the crossed opening reserves at full scale."""
    from collections import Counter

    if layers is None:
        layers = {"H-NOTE", "H-CUT", "H-ACCESS", "H-EDGE", "H-PASS"}

    def point(p):
        return (round(p[0], 5), round(p[1], 5))

    def edge(layer, a, b):
        return layer, tuple(sorted((point(a), point(b))))

    def ring(layer, points):
        return [
            edge(layer, a, b)
            for a, b in zip(points, points[1:] + points[:1], strict=True)
        ]

    wanted = Counter()
    for item in doc["entities"]:
        if item["layer"] not in layers:
            continue
        if item["kind"] == "line":
            wanted[edge(item["layer"], item["start"], item["end"])] += 1
        if item["kind"] == "polyline":
            wanted.update(ring(item["layer"], item["points"]))
    if not wanted:
        return 0
    found = Counter()
    for element in ezdxf.readfile(path).modelspace():
        layer = element.dxf.layer
        if layer not in layers:
            continue
        if element.dxftype() == "LINE":
            found[edge(layer, element.dxf.start, element.dxf.end)] += 1
        if element.dxftype() == "LWPOLYLINE":
            if element.has_arc or not element.closed:
                raise ValueError("Distorted reserve on reopened sheet")
            found.update(ring(layer, list(element.get_points("xy"))))
    if wanted != found:
        raise ValueError("Reopened leader or opening reserve differs")
    return sum(found.values())


def terminal_spans(plan, index, items=None):
    """Allow a setting-out dimension across a short, straight two-port assembly."""
    nodes, ducts = floor_parts(plan, index)
    for room in plan.get("room_layout", {}).get("issued", {}).values():
        unit = room["unit"]
        if room["pairs"] != 1 or unit not in nodes:
            continue
        pair = {}
        for row in ducts.values():
            if unit not in (row["a"], row["b"]):
                continue
            tag, port = (row["b"], "end") if row["a"] == unit else (row["a"], "start")
            if tag not in nodes or nodes[tag]["kind"] != "terminal":
                continue
            if items is None:
                point = row[port]
            else:
                (physical,) = items[tag]["ports"]
                point = physical["xyz"]
            pair[row["system"]] = point
        if pair.keys() == {"S", "E"}:
            a, b = pair["S"], pair["E"]
            if abs(a[2] - b[2]) < 1e-6:
                yield unit, a, b


def check_dimensions(plan, receipt, index, path):
    """Tie each AutoCAD extension line to the actual pair of Revit ports."""
    _, ducts = floor_parts(plan, index)
    items = dict(receipt["items"])
    for unit, a, b in terminal_spans(plan, index, items):
        key = "span/" + unit
        ducts[key] = items[key] = dict(
            ports=[dict(xyz=a), dict(xyz=b)], m=math.dist(a, b)
        )
    return check_pairs(ezdxf.readfile(path), ducts, items)


def check_pairs(doc, ducts, items, *, projected=False):
    dims = doc.modelspace().query("DIMENSION")
    if doc.units != 4 or not dims:
        raise ValueError("Expected a dimensioned floor in millimetres")
    result = {}
    for dim in dims:
        if (
            dim.dimtype not in (0, 1)
            or dim.dxf.text not in (None, "", "<>")
            or dim.override().get("dimlfac", 1) != 1
        ):
            raise ValueError("Expected an automatic full-scale service dimension")
        ends = [dim.dxf.defpoint2.vec2, dim.dxf.defpoint3.vec2]
        length = dim.get_measurement()
        matches = []
        for mark in ducts:
            run = items[mark]
            a, b = (p["xyz"] for p in run["ports"])
            if not projected and abs(a[2] - b[2]) > 1e-6:
                continue
            expected = math.dist(a[:2], b[:2]) if projected else run["m"]
            if abs(1000 * expected - length) > 0.01:
                continue
            millimetres = [(1000 * x, 1000 * y) for x, y, _ in (a, b)]
            if any(
                all(math.dist(p, q) <= 0.01 for p, q in zip(order, ends))
                for order in (millimetres, millimetres[::-1])
            ):
                matches.append(mark)
        if len(matches) != 1 or matches[0] in result:
            raise ValueError("Check dimension endpoints against reopened service ports")
        result[matches[0]] = length
    return result


def duty_leaders(
    page,
    anchors,
    frame,
    blocked,
    reserved,
    offsets,
    detailed,
    captions,
    *,
    side,
    elbows=False,
):
    """Retry a congested register without changing the plotted duty or font.

    Only the full side layout has room for distant leaders. Keep the close
    poses first. No text or strokes are written until the whole set fits.
    """
    passes = [(detailed, False), (captions, False)]
    if side:
        compact = {
            k: [" ".join(line.split()) for line in rows] for k, rows in captions.items()
        }
        if compact != captions:
            passes.append((compact, False))
        passes.append((captions, True))
    for i, (labels, refine) in enumerate(passes):
        try:
            return bank_annotation.leaders(
                page,
                anchors,
                frame,
                blocked,
                reserved,
                offsets=offsets,
                captions=labels,
                spread=side,
                refine=refine,
                elbows=elbows,
            )
        except ValueError:
            if i + 1 == len(passes):
                raise


def floor(plan, receipt, index, name, *, side=False, fill=False):
    """Use the full vertical drawing frame only after ordinary label search fails."""
    if fill and not side:
        raise ValueError("Full-height plans require the side schedule")

    lv = plan["levels"][index]
    nodes, ducts = floor_parts(plan, index)
    shapes = {tag: p for tag, p, _, _ in bodies(plan) if tag in nodes or tag in ducts}
    pipes = {}
    if any("pipe" in c for c in lv.get("air_openings", [])):
        pipes = {
            k: r for k, r in plan["services"]["pipes"].items() if r["floor"] == index
        }
        equipment = {
            r["b"]: plan["services"]["equipment"][r["b"]] for r in pipes.values()
        }
        nodes = {**nodes, **equipment}
        shapes.update({k: p for k, p, _, _ in bodies(dict(nodes=equipment, ducts={}))})
    outlines = [sh.Polygon(r["ring"]) for r in lv["boundaries"]]
    x, y, u, v = sh.total_bounds([*outlines, *shapes.values()])
    width, height = (475, 461 if fill else 405) if side else (730, 298)
    cx, cy = (278, 293 if fill else 294) if side else (418, 350)
    scale = next(
        (
            s
            for s in (20, 25, 40, 50, 75, 100, 125, 150, 200, 250, 300, 400, 500)
            if (u - x) * 1000 / s <= width and (v - y) * 1000 / s <= height
        ),
        None,
    )
    if not scale:
        raise ValueError("Use smaller coordinated plan areas")
    page = bank_sheet.Page(
        cover(plan),
        name,
        "Air distribution    /    " + plan["storey_names"][plan["storeys"][index]],
        scale,
        [500 * (x + u) - cx * scale, 500 * (y + v) - cy * scale],
    )
    bounds = (
        page.pt(24, 62 if fill else 68) + page.pt(530, 524 if fill else 518)
        if side
        else page.pt(24, 178) + page.pt(812, 518)
    )
    window = sh.box(*[v / 1000 for v in bounds])
    background = []
    if "room_layout" in plan:
        page.doc["layers"]["H-ACCESS"] = dict(color=8, lineweight=25)
        page.text(
            14,
            538,
            "H-ACCESS    /    Keep end panels clear. Proposed balanced ventilation in selected rooms. Check exhaust re-entry."
            if "ventilation" in plan["room_layout"]["brief"]
            else "H-ACCESS    /    End panel access. Keep clear. Local recirculation only. Coordinate ventilation separately.",
            3.4,
        )
    if any(k.startswith("SE-") for k in lv["objects"]):
        page.doc["layers"]["H-EDGE"] = dict(color=1, lineweight=40)
        page.text(
            14,
            529,
            "H-EDGE    /    Partial soffit. Keep edge zone clear. See report for opening, allowance and closest service.",
            3.4,
        )
    for kind, els in lv["objects"].items():
        if kind.startswith("CZ-"):
            continue
        profiles = [sh.Polygon(s["rings"][0], s["rings"][1:]) for s in els]
        if profiles:
            background.append(
                (
                    sh.union_all(profiles).intersection(window),
                    "H-EDGE"
                    if kind.startswith("SE-")
                    else "H-ACCESS"
                    if kind.startswith("MA-")
                    else "A-WALL"
                    if kind in ("COLUMN", "WALL")
                    else "A-OPEN",
                )
            )
    if lv.get("air_openings"):
        from .bank_space import cut_outline

        page.doc["layers"]["H-PASS"] = dict(color=1, lineweight=40)
        page.text(
            466, 529, "H-PASS    /    Proposed openings. See M-401 onwards.", 3.4, True
        )
        for cut in lv["air_openings"]:
            background.append((cut_outline(cut), "H-PASS"))
    for pair in plan.get("reserved_openings", []):
        if pair["floor"] != plan["storeys"][index]:
            continue
        keepout = sh.from_wkt(pair["wkt"])
        background.append((keepout, "H-CUT"))
        points = list(keepout.exterior.coords)
        for i in (0, 1):
            page.line(*page.world(*points[i]), *page.world(*points[i + 2]), "H-CUT")
    branches = terminal_branches(plan)
    anchors = {}
    if pipes:
        from .routed_details import INK

        page.text(
            466,
            538,
            "L liquid    /    G gas    /    C condensate. See M-501 onwards.",
            3.4,
            True,
        )
        for k, (color, weight) in INK.items():
            page.doc["layers"]["H-PIPE-" + k] = dict(color=color, lineweight=weight)
        for mark, r in pipes.items():
            live = receipt["services"]["items"][mark]
            a, b = [page.world(*live[k][:2]) for k in ("start", "end")]
            page.line(*a, *b, "H-PIPE-" + r["service"])
    for tag, r in ducts.items():
        ink = "H-SUPPLY" if r["system"] in ("S", "OA") else "H-EXTRACT"
        envelope(page, shapes[tag], ink)
        a, b = [page.world(*r[end][:2]) for end in ("start", "end")]
        length = math.dist(a, b)
        if length >= 10:
            dx, dy = [(j - i) / length for i, j in zip(a, b)]
            arrow(
                page, a[0] + length * dx * 0.45, a[1] + length * dy * 0.45, dx, dy, ink
            )
    for tag, n in nodes.items():
        p = shapes[tag]
        envelope(page, p, "H-UNIT")
        if n["kind"] == "joint":
            continue
        if n["kind"] == "terminal":
            a, b, c, d = list(p.exterior.coords)[:4]
            page.line(*page.world(*a), *page.world(*c), "H-UNIT")
            page.line(*page.world(*b), *page.world(*d), "H-UNIT")
        x0, y0 = page.world(*n["xyz"][:2])
        if n["kind"] == "AHU" and 1000 * min(n["size"][:2]) / scale >= max(
            8, 3 * len(tag) + 2
        ):
            page.text(x0 - 1.28 * len(tag), y0 - 1.5, tag, 3, True)
        else:
            anchors[tag] = (x0, y0)
    offsets = {k: 2.0 + 500 * max(nodes[k]["size"][:2]) / scale for k in anchors}
    # Preserve holes when checking the projected walls. A closed inner ring
    # surrounds free floor area and is not an independent solid obstruction.
    blocked = [
        sh.transform(p, lambda xy: (1000 * xy - page.origin) / scale)
        for p, _ in background
    ]
    captions = {}
    for k in anchors:
        captions[k] = [k]
        if k in branches:
            row = receipt["items"][branches[k]]
            mode = {"S": "SA", "E": "RA", "X": "EX"}[
                plan["ducts"][branches[k]]["system"]
            ]
            captions[k] = [mode + "  " + k, f"D{row['mm']:g}   {row['q']:.1f}"]
    # Reserve a legible reference before labelling. Add other run lengths
    # only where their extension lines also clear all final annotations.
    frame = (13, 62, 542, 524) if side else (13, 175, 824, 524)
    labels_frame = frame if side else (12, 175, 824, 524)
    candidates = sorted(
        (r for r in ducts.values() if abs(r["start"][2] - r["end"][2]) < 1e-6),
        key=lambda r: -r["m"],
    )
    reserved = []
    deferred = []
    for r in candidates:
        pair = [page.world(*r[side][:2]) for side in ("start", "end")]
        if math.dist(*pair) < 20:
            continue
        if reserved:
            deferred.append(pair)
            continue
        try:
            reserved = bank_annotation.dimensions(
                page, [pair], frame, blocked=blocked, oblique=True
            )
        except ValueError:
            continue
    if not reserved:
        for unit, a, b in terminal_spans(plan, index):
            pair = [page.world(*pt[:2]) for pt in (a, b)]
            if math.dist(*pair) < 20:
                continue
            try:
                reserved = bank_annotation.dimensions(
                    page, [pair], frame, blocked=blocked, oblique=True
                )
            except ValueError:
                continue
            page.text(
                465,
                538,
                unit
                + "    /    Dimension between supply and return necks. See table for duct lengths.",
                3.4,
            )
            break
        if not reserved:
            raise ValueError("No legible aligned duct dimension on " + name)
    detailed = {k: list(v) for k, v in captions.items()}
    for k in anchors.keys() & branches.keys():
        room = plan["room_numbers"][nodes[k]["room"]]
        detailed[k].append(f"Rm {room}   /   {branches[k]}")
    for lines in (detailed, captions):
        try:
            boxes = bank_annotation.tags(
                page,
                anchors,
                labels_frame,
                blocked + reserved,
                offsets=offsets,
                captions=lines,
            )
        except ValueError:
            if lines is detailed:
                continue
            try:
                boxes = duty_leaders(
                    page,
                    anchors,
                    labels_frame,
                    blocked,
                    reserved,
                    offsets,
                    detailed,
                    captions,
                    side=side,
                    elbows=fill,
                )
            except ValueError:
                if not side and (u - x) * 1000 / scale <= 475:
                    return floor(plan, receipt, index, name, side=True)
                if side and not fill:
                    return floor(plan, receipt, index, name, side=True, fill=True)
                raise
        reserved.extend(boxes)
        break
    for pair in deferred:
        try:
            reserved.extend(
                bank_annotation.dimensions(
                    page,
                    [pair],
                    frame,
                    blocked=blocked,
                    oblique=True,
                    reserved=reserved,
                )
            )
        except ValueError:
            continue
    for p, ink in background:
        envelope(page, p, ink)
    if side:
        page.line(552, 58, 552, 522)
        page.text(562, 505, "TERMINAL DUTIES", 4, True)
        page.text(
            562,
            492,
            "SA    Supply       /       RA    Return       /       EX    Extract",
            3.4,
        )
        page.text(562, 481, "D in mm followed by air volume in m3/h", 3.4)
        page.text(562, 467, "Level datum    " + elevation(lv["z"]) + " m", 3.5, True)
    else:
        page.line(9, 157, 826, 157)
        page.text(14, 142, "TERMINAL DUTIES", 4, True)
        page.text(
            205,
            142,
            "SA    Supply       /       RA    Return       /       EX    Extract       /       D in mm followed by air volume in m3/h",
            3.4,
        )
        page.text(638, 142, "Level datum    " + elevation(lv["z"]) + " m", 3.5, True)
    rows = []
    for k in sorted(nodes):
        if k not in branches:
            continue
        t = nodes[k]
        actual = receipt["items"][branches[k]]
        rows.append(
            [
                plan["room_numbers"][t["room"]],
                k,
                branches[k],
                f"{actual['mm']:g}",
                f"{actual['q']:.1f}",
                f"{1000 * actual['m']:.1f}",
                elevation(receipt["items"][k]["xyz"][2]),
            ]
        )
    block = 24 if side else 8
    if len(rows) > 24:
        page.text(
            562 if side else 15,
            450 if side else 120,
            "Refer to the branch register for individual duties.",
            4,
        )
    for i in range(0, len(rows) if len(rows) <= 24 else 0, block):
        page.table(
            562 if side else 14 + 272 * (i // block),
            441 if side else 126,
            260,
            [0, 39, 85, 131, 156, 189, 228],
            ["Room", "Terminal", "Branch", "Dia", "m3/h", "Run mm", "CL m"],
            rows[i : i + block],
            12 if side else 8.2,
        )
    return page.doc


def register_pages(rows, summary):
    """Share a sheet between duct and pressure rows without orphaning the latter."""
    pages = max(1, math.ceil(len(rows) / 24))
    while (
        12.7 * math.ceil(len(rows) / pages) + 10 * math.ceil(len(summary) / pages)
        > 364.81
    ):
        pages += 1
    for i in range(pages):
        yield tuple(
            seq[i * len(seq) // pages : (i + 1) * len(seq) // pages]
            for seq in (rows, summary)
        )


def drawings(plan, receipt):
    from . import routed_penetrations, routed_schematic, routed_sections

    for i in range(len(plan["levels"])):
        name = "M-" + str(101 + i)
        yield name, floor(plan, receipt, i, name)
    yield from routed_schematic.drawings(plan, receipt, cover(plan, register=True))
    yield from routed_sections.drawings(plan, receipt, cover(plan))
    yield from routed_penetrations.drawings(plan, cover(plan))
    if "services" in plan:
        from . import routed_details

        yield from routed_details.drawings(plan, receipt)
    rows = []
    for k, r in sorted(plan["ducts"].items(), key=lambda x: (x[1]["circuit"], x[0])):
        live = receipt["items"][k]
        z = next(
            (
                plan["nodes"][n]["room"]
                for n in (r["a"], r["b"])
                if plan["nodes"][n]["kind"] == "terminal"
            ),
            "-",
        )
        rows.append(
            [
                k,
                r["circuit"],
                r["a"],
                r["b"],
                plan["room_numbers"].get(z, z),
                f"{live['mm']:g}",
                f"{live['q']:.1f}",
                f"{live['m']:.3f}",
                f"{r['velocity_ms']:.2f}",
                f"{r['pa']:.2f}",
                elevation(r["start"][2]),
                elevation(r["end"][2]),
            ]
        )
    summary = []
    protected = any("reserve_pa" in p for p in plan["pressure"].values())
    for code, study in sorted(plan["pressure"].items()):
        first, final = study["initial"], study["final"]
        summary.append(
            [
                code,
                final["root"],
                final["critical"],
                f"{final['q_m3h']:.1f}",
                f"{first['required_pa']:.2f}",
                f"{final['required_pa']:.2f}",
                f"{study['available_pa']:.2f}",
                *([f"{study.get('reserve_pa', 0):.2f}"] if protected else []),
                f"{study['available_pa'] - study.get('reserve_pa', 0) - final['required_pa']:.2f}",
                str(len(study["changes"])),
            ]
        )
    for i, (schedule, critical) in enumerate(register_pages(rows, summary)):
        name = "M-" + str(601 + i)
        page = bank_sheet.Page(
            cover(plan, register=True),
            name,
            "Air distribution    /    Duct schedule",
            1,
            [0, 0],
            register=True,
        )
        page.text(
            15,
            512,
            "REOPENED MODEL    /    Airflow, nominal diameter and developed straight length",
            4.4,
            True,
        )
        page.text(
            15,
            499,
            "Order from inlet to outlet. Centre levels use the IFC survey datum. Pressure includes the specified local loss coefficient on each run.",
            3.6,
        )
        page.table(
            14,
            478,
            808,
            [0, 87, 177, 265, 356, 423, 464, 521, 578, 630, 692, 749],
            [
                "Mark",
                "Circuit",
                "From",
                "To",
                "Room",
                "Dia",
                "m3/h",
                "L  m",
                "m/s",
                "Loss  Pa",
                "In  m",
                "Out  m",
            ],
            schedule,
            12.7,
        )
        if critical:
            anchor = 139 + 10 * max(len(critical) - 6, 0)
            page.text(
                14,
                anchor + 16,
                "CRITICAL PATHS    /    Pressure in Pa at the scheduled airflow",
                4,
                True,
            )
            page.table(
                14,
                anchor,
                808,
                [0, 100, 200, 300, 377, 449, 518, 588, 648, 710]
                if protected
                else [0, 100, 200, 300, 389, 474, 555, 638, 710],
                [
                    "Circuit",
                    "Unit",
                    "End",
                    "m3/h",
                    "Initial",
                    "Final",
                    "Allowance",
                    *(["Reserve"] if protected else []),
                    "Spare",
                    "Upsized runs",
                ],
                critical,
                10,
            )
        page.text(
            14,
            64,
            "Pressure is a design calculation. Verify operating points and balancing by test.",
            3.4,
        )
        yield name, page.doc
    if "fans" in plan:
        yield from fan_schedules(plan, receipt)
        if "supply_outlets" in plan.get("room_layout", {}).get("brief", {}):
            from . import outlet_schedule

            index = 701 + (len(plan["fans"]) + 11) // 12
            yield from outlet_schedule.drawings(
                plan, receipt, cover(plan, register=True), index
            )
    if plan.get("ceiling_reserves"):
        yield from ceiling_schedules(plan)
    from . import outlet_plan

    yield from outlet_plan.drawings(plan, cover(plan))
    if "controls" in plan:
        from . import routed_seasons

        yield from routed_seasons.drawings(plan, receipt, cover(plan, register=True))


def ceiling_schedules(plan):
    rows = []
    for room, v in sorted(plan["ceiling_reserves"].items()):
        rows.append(
            [
                plan["room_numbers"][room],
                str(v["level"]),
                v["basis"],
                elevation(v["soffit_m"]),
                f"{v['depth_m'] * 1000:.1f}",
                elevation(v["underside_m"]),
                v["limiting_mark"],
                elevation(v["underside_m"] - v["clearance_m"]),
                f"{v['clearance_m'] * 1000:.1f}",
                f"{v['minimum_clearance_m'] * 1000:.1f}",
            ]
        )
    for start in range(0, len(rows), 24):
        name = "M-" + str(801 + start // 24)
        header = cover(plan, register=True)
        header.update(
            units="Level elevations in m    /    Depth and clearance in mm",
            note="Keep the full room footprint clear between the lower limit and the declared soffit. Check supports and insulation separately.",
        )
        if ceiling_reserve.surveyed(plan):
            header["note"] = (
                "IFC ceiling surfaces restrict service height. Depth denotes excluded space. Confirm thickness, supports and insulation."
            )
        page = bank_sheet.Page(
            header,
            name,
            "Ceiling coordination    /    Overhead exclusions",
            1,
            [0, 0],
            register=True,
        )
        page.text(
            15, 512, "ROOM LIMITS    /    Exclusions above air services", 4.4, True
        )
        page.text(
            15,
            497,
            "EL uses the IFC datum. The governing mark has the smallest vertical gap to the underside of the reserved zone.",
            3.4,
        )
        page.table(
            14,
            468,
            808,
            [0, 70, 113, 186, 262, 333, 408, 598, 680, 740],
            [
                "Room",
                "Level",
                "Basis",
                "Soffit EL",
                "Depth",
                "Limit EL",
                "Governing service",
                "Top EL",
                "Gap",
                "Required",
            ],
            rows[start : start + 24],
            14,
        )
        yield name, page.doc


def fan_schedules(plan, receipt):
    rows = []
    for tag, fan in sorted(plan["fans"].items()):
        unit = fan["unit"]
        if receipt["items"][unit]["selection"] != plan["nodes"][unit]["selection"]:
            raise ValueError("Unverified fan setting " + tag)
        for state in ("clean", "loaded"):
            duty = fan[state]
            rows.append(
                [
                    tag,
                    unit,
                    fan["selected"],
                    " + ".join(fan["circuits"]),
                    state,
                    f"{fan['q_m3h']:.1f}",
                    f"{duty['pressure_pa']:.2f}",
                    f"{duty['speed_ratio']:.1%}",
                    f"{duty['electric_w']:.2f}",
                    fan["curve_basis"],
                ]
            )
    for start in range(0, len(rows), 24):
        name = "M-" + str(701 + start // 24)
        header = cover(plan, register=True)
        header["units"] = (
            "Air in m3/h    /    Total pressure in Pa    /    Electrical input in W"
        )
        page = bank_sheet.Page(
            header,
            name,
            "Air distribution    /    Fan schedule",
            1,
            [0, 0],
            register=True,
        )
        page.text(
            15,
            512,
            "VARIABLE SPEED    /    Constant volume at the scheduled duty",
            4.4,
            True,
        )
        page.text(
            15,
            497,
            "Pressure includes both air paths where listed together. Verify operating range, controls and filter loading with the supplier.",
            3.4,
        )
        page.table(
            14,
            468,
            808,
            [0, 81, 164, 251, 414, 483, 547, 607, 661, 727],
            [
                "Fan",
                "Unit",
                "Option",
                "Circuits",
                "Filter",
                "m3/h",
                "Pa",
                "Speed",
                "Input W",
                "Curve",
            ],
            rows[start : start + 24],
            14,
        )
        page.text(
            15,
            75,
            "Calculated duties. Balance each branch and measure flow in service. See the performance review for limits and reserves.",
            3.4,
        )
        yield name, page.doc
