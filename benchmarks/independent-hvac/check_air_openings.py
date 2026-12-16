"""Remeasure square duct crossings in raw walls, Revit solids and native plots."""

from collections import Counter, defaultdict
import math

import ezdxf
import ifcopenshell
import ifcopenshell.geom as geom
import shapely as sh
from shapely.affinity import rotate

from check_room_thermal import geometry
from check_wall_leaves import full, walls
from parity import require


def inspect_wall(pieces, chord, width, z):
    footprint = chord.buffer(width / 2, cap_style="flat")
    top, bottom = z + width / 2, z - width / 2
    # Allow 0.1 mm for CAD and host round-off, retain thin obstructions.
    inner = footprint.buffer(-0.0001)
    require(not inner.is_empty, "Empty air opening")
    for p, lo, hi in pieces:
        if min(top, hi) - max(bottom, lo) > 1e-6:
            require(p.intersection(inner).area < 1e-8, "Infill in air opening")
    full(pieces, inner, top, top + 0.009)
    full(pieces, inner, bottom - 0.009, bottom)
    for side in (-1, 1):
        edge = sh.offset_curve(chord, side * width / 2)
        jamb = (
            edge.buffer(0.009, cap_style="flat").difference(footprint).buffer(-0.0001)
        )
        require(not jamb.is_empty, "Missing wall return")
        full(pieces, jamb, bottom, top)
    return footprint


def portals(ref):
    result = {}
    if ref is None:
        return result
    before = ref["room"]
    for step in ref.get("via", []):
        result[step["wall_guid"]] = dict(room=before, next_room=step["room"])
        before = step["room"]
    result[ref["wall_guid"]] = dict(room=before)
    require(len(result) == 1 + len(ref.get("via", [])), "Repeated passage reference")
    return result


def continuity(mark, ref, found, axis, native, limits, numbers):
    """Measure the pipe stations in the reopened rooms independently."""
    chain = portals(ref)
    actual = sorted(found, key=lambda v: axis.project(sh.Point(v["centre_m"][:2])))
    require([v["wall"] for v in actual] == list(chain), "Pipe wall crossing " + mark)
    if len(actual) < 2:
        return
    start = 0.0
    for cut in actual:
        key = cut["room"]
        matches = [
            room
            for room in native["enclosures"]
            if room["kind"] == "Room" and room["number"] == numbers[key]
        ]
        require(
            len(matches) == 1 and len(matches[0]["loops"]) == 1, "Transit room " + key
        )
        poly = sh.Polygon(
            [pt[:2] for edge in matches[0]["loops"][0] for pt in edge[:-1]]
        )
        mid = axis.project(sh.Point(cut["centre_m"][:2]))
        end = mid - cut["depth_m"] / 2
        require(end > start, "Incomplete segment " + mark)
        chord = sh.LineString([axis.interpolate(start), axis.interpolate(end)])
        width = cut["diameter_mm"] / 2000 + limits["clearance_m"]
        require(
            abs(poly.intersection(axis).length - chord.length) < 1e-5
            and chord.buffer(width, cap_style="flat").difference(poly).area < 1e-6,
            "Reopened corridor " + key + " / " + mark,
        )
        start = mid + cut["depth_m"] / 2


def survey(path, source, native, plan):
    model = ifcopenshell.open(str(path))
    north = {
        round(math.degrees(math.atan2(*c.TrueNorth.DirectionRatios[:2])), 9)
        for c in model.by_type(
            "IfcGeometricRepresentationContext", include_subtypes=False
        )
        if c.TrueNorth
    }
    require(len(north) == 1, "Ambiguous IFC frame")
    settings = geom.settings()
    settings.set(settings.USE_WORLD_COORDS, True)
    settings.set(settings.DISABLE_OPENING_SUBTRACTIONS, True)
    layers = []
    for w in model.by_type("IfcWall"):
        if not w.Representation:
            continue
        shape, lo, hi, valid = geometry(w, settings)
        layers.append(
            (rotate(shape, next(iter(north)), origin=(0, 0)), lo, hi, w, valid)
        )
    index = sh.STRtree([item[0] for item in layers])
    pieces = None
    inventory = {e["mark"]: e for e in native["elements"]}
    limits = source["clearance"]
    openings = {}
    pipes = {}
    for groups in source.get("services", {}).values():
        for kind, group in groups.items():
            for code in ("C",) if kind == "drain" else ("L", "G"):
                dim = group[code]
                pipes[dim["mark"]] = (code, dim, group.get("passage"))
    for circuit in [*source["circuits"].values(), dict(ducts=pipes)]:
        for mark in circuit["ducts"]:
            element = inventory[mark]
            a, b = element["axis_m"]
            axis = sh.LineString([a[:2], b[:2]])
            if axis.length < 1e-6:
                continue
            diameter = element["diameter_mm"]
            if mark in pipes:
                code, dims, passage = pipes[mark]
                diameter = max(48.0, dims["od_mm"] + 2 * dims["insulation_mm"])
            for j in index.query(axis, predicate="intersects"):
                boundary, lo, hi, wall, valid = layers[j]
                chord = axis.intersection(boundary)
                if not isinstance(chord, sh.LineString) or chord.length <= 1e-6:
                    continue
                side = diameter / 1000 + 2 * limits["opening_margin_m"]
                z = a[2]
                if mark in pipes:
                    grade = (a[2] - b[2]) / axis.length
                    ends = [
                        a[2] - axis.project(sh.Point(p)) * grade for p in chord.coords
                    ]
                    z = sum(ends) / 2
                    side = (
                        math.ceil(
                            1000
                            * (abs(ends[0] - ends[-1]) + 2 * limits["opening_margin_m"])
                            + diameter / math.cos(math.atan(grade))
                            - 1e-6
                        )
                        / 1000
                    )
                if min(hi, z + side / 2) <= max(lo, z - side / 2):
                    continue
                require(
                    valid
                    and (
                        wall.GlobalId in portals(passage)
                        if mark in pipes
                        else abs(z - b[2]) < 1e-6
                    )
                    and z - side / 2 >= lo + 0.01 - 1e-6
                    and z + side / 2 + max(0.01, limits["opening_head_m"]) <= hi + 1e-6
                    and all(
                        sh.Point(p).distance(chord) > 0.02 - 1e-6 for p in axis.coords
                    ),
                    "Invalid wall crossing " + mark,
                )
                if pieces is None:
                    pieces = walls(native)
                profile = inspect_wall(pieces, chord, side, z)
                both = chord.buffer(side / 2 + 0.009, cap_style="flat")
                require(
                    boundary.buffer(2e-6).covers(both)
                    and axis.buffer(side / 2, cap_style="flat")
                    .intersection(boundary)
                    .symmetric_difference(profile)
                    .area
                    < 1e-6,
                    "Oblique crossing " + mark,
                )
                centre = [*chord.centroid.coords[0], z]
                ref = (mark, "s" + str(wall.id()))
                require(ref not in openings, "Duplicate duct crossing")
                openings[ref] = dict(
                    centre_m=centre,
                    wall=wall.GlobalId,
                    opening_m=side,
                    depth_m=chord.length,
                    diameter_mm=diameter,
                    shape=profile,
                    **(
                        dict(pipe=code, **portals(passage)[wall.GlobalId])
                        if mark in pipes
                        else {}
                    ),
                )
    for mark, (_, _, ref) in pipes.items():
        a, b = inventory[mark]["axis_m"]
        continuity(
            mark,
            ref,
            [v for (k, _), v in openings.items() if k == mark],
            sh.LineString([a[:2], b[:2]]),
            native,
            limits,
            plan["room_numbers"],
        )
    claimed = [
        (i, c) for i, level in enumerate(plan["levels"]) for c in level["air_openings"]
    ]
    require(
        len(openings) == len(claimed)
        and openings.keys() == {(c["duct"], c["wall"]) for _, c in claimed},
        "Air crossing inventory",
    )
    for i, c in claimed:
        v = openings[c["duct"], c["wall"]]
        require(
            c["approval"] == "required"
            and c.get("pipe") == v.get("pipe")
            and (
                "pipe" not in v
                or c["room"] == v["room"]
                and c.get("next_room") == v.get("next_room")
                and abs(c["envelope_mm"] - v["diameter_mm"]) < 1e-6
            )
            and c["probe"] == c["duct"] + "@" + c["wall"]
            and c["guid"] == v["wall"]
            and math.dist(c["centre_m"], v["centre_m"]) < 1e-5
            and abs(c["opening_m"] - v["opening_m"]) < 1e-6
            and abs(c["depth_m"] - v["depth_m"]) < 1e-5,
            "Air opening record",
        )
        v["plan"] = f"M-{101 + i}"
    return openings


def dimensions(cad, groups):
    model = cad.modelspace()
    circles = sorted(
        model.query('CIRCLE[layer=="H-UNIT"]'), key=lambda e: -e.dxf.center.y
    )
    squares = sorted(
        model.query('LWPOLYLINE[layer=="H-CUT"]'),
        key=lambda e: -e.get_points("xy")[0][1],
    )
    require(len(groups) == len(circles) == len(squares) > 0, "Air opening details")
    expected = Counter()
    for i, (circle, square) in enumerate(zip(circles, squares, strict=True), 1):
        diameter, side, depth = groups["W" + str(i).zfill(2)]
        x, y = circle.dxf.center.vec2
        shape = sh.Polygon(square.get_points("xy"))
        require(
            square.closed
            and not square.has_arc
            and abs(circle.dxf.radius * 2 - diameter) < 0.01
            and sh.box(
                x - side / 2, y - side / 2, x + side / 2, y + side / 2
            ).hausdorff_distance(shape)
            < 0.01,
            "Wall face detail",
        )
        expected.update((round(side, 2), round(side, 2), round(depth, 2)))
    measured = Counter()
    for dim in model.query("DIMENSION"):
        a, b = dim.dxf.defpoint2.vec2, dim.dxf.defpoint3.vec2
        require(
            dim.dimtype in (0, 1)
            and dim.dxf.text in ("<>", "", None)
            and dim.override().get("dimlfac", 1) == 1
            and abs(dim.get_measurement() - math.dist(a, b)) < 0.01,
            "Opening dimension override",
        )
        measured[round(dim.get_measurement(), 2)] += 1
    require(measured == expected, "Wall dimensions or units")


def verify(model, source, native, plan, files, capture, fields):
    openings = survey(model, source, native, plan)
    register = {}
    for index, file in enumerate(files, 1):
        name = file.parent.name
        if not name.startswith(("M-4", "M-1")):
            continue
        cad = ezdxf.readfile(capture / f"sheet-{index:02}/source-export.dxf")
        require(cad.units == 4, "Opening sheet units")
        if name.startswith("M-1"):
            paths = [v["shape"] for v in openings.values() if v["plan"] == name]
            for q in cad.modelspace().query('*[layer=="H-PASS"]'):
                require(
                    q.dxftype() == "LWPOLYLINE" and not q.has_arc and q.closed,
                    "Wall crossing marker",
                )
                polygon = sh.Polygon(
                    [(x / 1000, y / 1000) for x, y in q.get_points("xy")]
                )
                matches = [
                    i
                    for i, p in enumerate(paths)
                    if p.hausdorff_distance(polygon) < 1e-5
                ]
                require(len(matches) == 1, "Displaced air penetration")
                paths.pop(matches[0])
            require(not paths, "Missing opening on " + name)
            pipe_ids = {
                k: v["pipe"]
                for (k, _), v in openings.items()
                if v["plan"] == name and "pipe" in v
            }
            if pipe_ids:
                lines = list(cad.modelspace().query("LINE"))
                for item in native["elements"]:
                    tag = item["mark"]
                    if tag not in pipe_ids:
                        continue
                    a, b = [tuple(c * 1000 for c in pt[:2]) for pt in item["axis_m"]]
                    require(
                        sum(
                            1
                            for line in lines
                            if line.dxf.layer == "H-PIPE-" + pipe_ids[tag]
                            and math.dist(line.dxf.start.vec2, a) < 0.01
                            and math.dist(line.dxf.end.vec2, b) < 0.01
                        )
                        == 1,
                        "Pipe plan centreline " + tag,
                    )
            continue
        lines = defaultdict(list)
        for t in cad.modelspace().query('TEXT[layer=="H-NOTE"]'):
            lines[round(t.dxf.insert.y, 3)].append((t.dxf.insert.x, t.dxf.text.strip()))
        groups = {}
        for line in lines.values():
            row = [v for _, v in sorted(line)]
            if (
                len(row) < 9
                or not row[-9].startswith("W")
                or not row[-8].startswith("M-")
            ):
                continue
            code, level, mark, wall, *values = row[-9:]
            ref = (mark, wall)
            require(
                ref in openings and ref not in register,
                "Penetration register inventory",
            )
            v = openings[ref]
            side, depth = v["opening_m"] * 1000, v["depth_m"] * 1000
            require(
                v["plan"] == level
                and all(
                    abs(float(n) - m) < 0.0051
                    for n, m in zip(
                        values,
                        [*[x * 1000 for x in v["centre_m"]], side, depth],
                        strict=True,
                    )
                ),
                "Penetration centre or size",
            )
            key = tuple(round(x, 5) for x in (v["diameter_mm"], side, depth))
            require(
                groups.setdefault(code, key) == key, "Incompatible section reference"
            )
            register[ref] = dict(sheet=name, detail=code)
        dimensions(cad, groups)
    require(openings.keys() == register.keys(), "Wall crossing details missing")
    result = {}
    for (mark, wall), row in openings.items():
        side = row["opening_m"] * 1000
        depth = row["depth_m"] * 1000
        printed = [
            mark,
            wall,
            f"{row['diameter_mm']:g}",
            *[f"{side:.2f}"] * 3,
            f"{depth:.2f}",
            f"{row['centre_m'][2] * 1000:.2f}",
        ]
        require(
            sum(fields[i : i + 8] == printed for i, t in enumerate(fields) if t == mark)
            == 1,
            "Air crossing report " + mark,
        )
        row.pop("shape")
        result[mark + "@" + wall] = dict(
            row, **register[mark, wall], approval="required"
        )
    return result
