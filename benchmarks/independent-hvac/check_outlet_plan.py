"""Compare the footprint drawing to reopened room loops and supply ports."""

from collections import Counter, defaultdict
import math

import shapely as sh

from parity import require


def check(rule, key, outline, regions, ends, elements, printed, number):
    centres = [elements[t]["origin_m"][:2] for t in sorted(ends)]
    near = math.inf
    totals = Counter()
    regions_by_end = {}
    gaps = []
    for tag, (point, part) in zip(sorted(ends), regions(outline, centres), strict=True):
        entry = ends[tag]
        centre = sh.Point(point)
        wall = outline.boundary.distance(centre)
        near = min(wall, near)
        require(
            wall >= rule["min_wall_m"] - 1e-6
            and abs(wall - entry["wall_m"]) < 1e-5
            and abs(entry["assigned_m2"] - part.area) < 1e-5,
            "Supply area or wall setback " + tag,
        )
        regions_by_end[tag] = part
        for stage, item in entry["states"].items():
            # Use dense polygon clipping, independent of the analytic integral.
            reach = centre.buffer(item["t50_m"], quad_segs=2048)
            area = part.intersection(reach).area
            require(
                abs(area - item["covered_m2"]) <= max(1e-5, part.area * 2e-6),
                "Assigned throw area " + tag,
            )
            totals[stage] += area
            if stage == "unchanged_speed":
                gaps.append(part.difference(reach))
    require(
        min(totals.values()) >= outline.area * (rule["min_coverage"] - 2e-6),
        "Coverage limit " + key,
    )
    area = math.fsum(r["assigned_m2"] for r in ends.values())
    normal, loaded = (
        math.fsum(r["states"][phase]["covered_m2"] for r in ends.values()) / area
        for phase in ("clean", "unchanged_speed")
    )
    row = [
        number,
        min(ends),
        str(len(ends)),
        f"{area:.2f}",
        f"{min(s['wall_m'] for s in ends.values()):.3f}",
        f"{normal:.1%}",
        f"{loaded:.1%}",
        f"{max(0.0, 1 - loaded) * area:.3f}",
    ]
    printed(row)
    return dict(
        row=row, wall=outline, cells=regions_by_end, gaps=sh.union_all(gaps), near=near
    )


def read_sheet(drawing):
    rings = defaultdict(list)
    texts = defaultdict(list)
    labels = []
    crosses = []
    hatch = []

    def point(p):
        return p.x / 1000, p.y / 1000

    require(drawing.units == 4, "Coverage drawing units")
    for item in drawing.modelspace():
        layer = item.dxf.layer
        if layer in ("H-GAP", "H-ZONE", "A-WALL"):
            require(
                item.dxftype() == "LWPOLYLINE" and item.closed and not item.has_arc,
                "Coverage outline layer",
            )
            poly = sh.Polygon([(x / 1000, y / 1000) for x, y in item.get_points("xy")])
            require(poly.is_valid and poly.area > 0, "Coverage polygon")
            rings[layer].append(poly)
        elif layer in ("H-HATCH", "H-SUPPLY"):
            require(item.dxftype() == "LINE", "Coverage stroke type")
            line = sh.LineString([point(item.dxf.start), point(item.dxf.end)])
            require(line.length > 0, "Empty coverage stroke")
            if layer == "H-HATCH":
                hatch.append(line)
            else:
                crosses.append(line)
        elif layer == "H-NOTE" and item.dxftype() == "TEXT":
            labels.append((point(item.dxf.insert), item.dxf.text.strip()))
    x_max = max(p.bounds[2] for p in rings["A-WALL"])
    marks = defaultdict(list)
    for (x, y), value in labels:
        if x > x_max:
            texts[round(y, 6)].append((x, value))
        else:
            marks[value].append((x, y))
    entries = [sorted(group) for group in texts.values() if len(group) == 8]
    headings = [
        group for group in entries if group[0][1] == "Room" and group[1][1] == "First"
    ]
    require(len(headings) == 1, "Supply coverage table columns")
    positions = [x for x, _ in headings[0]]
    require(
        all(
            abs(x - a) < 1e-6
            for group in entries
            for a, (x, _) in zip(positions, group, strict=True)
        ),
        "Outlet coverage table alignment",
    )
    rows = [[v for _, v in group] for group in entries]
    return rings, rows, crosses, hatch, marks


def same(parts, expected, category):
    actual = list(parts)
    for p in expected:
        match = [
            i
            for i, v in enumerate(actual)
            if v.hausdorff_distance(p) < 1e-5 and abs(v.area - p.area) < 1e-5
        ]
        require(len(match) == 1, "Coverage " + category)
        actual.pop(match[0])
    require(not actual, "Extra coverage " + category)


def verify(sheets, checks, elements):
    rows = {c["row"][1]: c for c in checks.values()}
    require(len(rows) == len(checks), "Repeated first outlet mark")
    for name, drawing in sheets.items():
        rings, texts, crosses, hatch, marks = read_sheet(drawing)
        entries = [v for v in texts if len(v) == 8 and v[1] in rows]
        require(
            entries and len(entries) == len(texts) - 1,
            "Missing or extra coverage schedule " + name,
        )
        group = []
        for item in entries:
            entry = rows.pop(item[1], None)
            require(
                entry is not None and item == entry["row"], "Coverage table " + name
            )
            group.append(entry)
        same(rings["A-WALL"], [c["wall"] for c in group], "room")
        stations = {t: area for c in group for t, area in c["cells"].items()}
        same(rings["H-ZONE"], stations.values(), "assignment")
        require(len(crosses) == 2 * len(stations), "Missing supply cross")
        for tag in stations:
            point = sh.Point(elements[tag]["origin_m"][:2])
            matches = [g for g in crosses if g.centroid.distance(point) < 1e-5]
            require(
                len(matches) == 2
                and matches[0].crosses(matches[1])
                and len(marks[tag]) == 1,
                "Supply symbol " + tag,
            )
            scale = matches[0].length / 4
            x, y = marks[tag][0]
            require(
                abs(x - point.x + 1.45 * len(tag) * scale) < 1e-5
                and abs(y - point.y - 3.5 * scale) < 1e-5,
                "Coverage leader " + tag,
            )
        expected = sh.union_all([c["gaps"] for c in group])
        area = math.fsum(c["wall"].area for c in group)
        outlines = sh.GeometryCollection()
        for ring in rings["H-GAP"]:
            outlines = outlines.symmetric_difference(ring)
        require(
            outlines.symmetric_difference(expected).area < max(1e-6, area * 1e-4),
            "Coverage gap " + name,
        )
        require(
            not hatch or outlines.buffer(1e-6).covers(sh.MultiLineString(hatch)),
            "Hatch outside gap",
        )
        require(expected.area < 1e-3 * area or hatch, "Missing gap hatching")
    require(not rows, "Missing coverage plan")
