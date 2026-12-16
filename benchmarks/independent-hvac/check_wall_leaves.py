"""Read IFC opening solids, fresh native wall faces, CAD reserves and the report.

Development-only readback. No design imports, producer probes or scoring.
"""

import math
from collections import defaultdict

import ezdxf
import ifcopenshell
import ifcopenshell.geom as geom
import ifcopenshell.util.shape as shape
import shapely as sh
from shapely.affinity import rotate

from parity import require


def footprint(rings):
    """Recover horizontal boundaries without relying on loop order or winding."""
    z = rings[0][0][2]
    out = sh.Polygon()
    for ring in rings:
        require(
            len(ring) >= 3 and all(abs(p[2] - z) < 1e-7 for p in ring),
            "Nonhorizontal wall cap",
        )
        p = sh.Polygon([q[:2] for q in ring])
        require(p.is_valid and p.area > 0, "Wall outline")
        out = out.symmetric_difference(p)
    require(out.geom_type == "Polygon" and out.is_valid, "Wall holes")
    return out, z


def walls(native):
    pieces = []
    for wall in native["context_walls"]:
        require("unavailable" not in wall and wall["solids"], "Unreadable native wall")
        for rec in wall["solids"]:
            a, z = footprint(rec["lower"])
            b, t = footprint(rec["upper"])
            require(
                t > z
                and a.symmetric_difference(b).area < 1e-6
                and abs(rec["volume_m3"] - a.area * (t - z)) < 1e-6,
                "Native wall volume",
            )
            pieces.append((a, z, t))
    require(pieces, "No reopened wall context")
    return pieces


def full(pieces, zone, lo, hi):
    """Check every vertical slice of a small test volume, including thin patches."""
    relevant = [
        (p, z, t)
        for p, z, t in pieces
        if z < hi - 1e-6 and t > lo + 1e-6 and p.intersects(zone)
    ]
    levels = sorted(
        {lo, hi, *(v for _, z, t in relevant for v in (z, t) if lo < v < hi)}
    )
    for start, end in zip(levels, levels[1:]):
        if end - start < 1e-6:
            continue
        section = sh.union_all([p for p, z, t in relevant if z < (start + end) / 2 < t])
        require(zone.difference(section).area < 1e-7, "Incomplete jamb or head")


def leaf(pieces, p, base, top):
    # Ignore only the numerical seam, never the cavity or an entire jamb.
    inner = p.buffer(-0.0001)
    require(not inner.is_empty and top > base, "Empty wall opening")
    for shape_, lo, hi in pieces:
        if min(top, hi) - max(base, lo) > 1e-6:
            require(inner.intersection(shape_).area < 1e-8, "Infill in reopened wall")
    full(pieces, inner, top, top + 0.009)
    pts = list(p.exterior.coords)
    w = max(math.dist(a, b) for a, b in zip(pts, pts[1:]))
    d = p.area / w
    sides = 0
    for a, b in zip(pts, pts[1:]):
        if abs(math.dist(a, b) - d) > 1e-5:
            continue
        jamb = (
            sh.LineString((a, b))
            .buffer(0.009, cap_style="flat")
            .difference(p)
            .buffer(-0.0001)
        )
        require(not jamb.is_empty, "Jamb test")
        full(pieces, jamb, base, top)
        sides += 1
    require(sides == 2, "Jamb count")
    return w, d


def body(settings, model, guid, host, north):
    v = model.by_guid(guid)
    require(
        v.is_a("IfcOpeningElement")
        and not v.HasFillings
        and len(v.VoidsElements) == 1
        and v.VoidsElements[0].RelatingBuildingElement.GlobalId == host,
        "Source void association",
    )
    item = geom.create_shape(settings, v)
    points = shape.get_vertices(item.geometry)
    base, top = map(float, (points[:, 2].min(), points[:, 2].max()))
    p = sh.MultiPoint(points[:, :2]).convex_hull
    require(
        p.geom_type == "Polygon"
        and p.minimum_rotated_rectangle.area - p.area < 1e-7
        and abs(shape.get_volume(item.geometry) - p.area * (top - base)) < 1e-6,
        "Source opening volume",
    )
    return (
        rotate(p.minimum_rotated_rectangle, north, origin=(0, 0)),
        base,
        top,
        "v" + str(v.id()),
    )


def compare_marks(cad, expected):
    zones = []
    cross = []
    for e in cad.modelspace():
        if e.dxf.layer != "H-CUT":
            continue
        if e.dxftype() == "LWPOLYLINE" and e.closed and not e.has_arc:
            zones.append(
                sh.Polygon([(x / 1000, y / 1000) for x, y in e.get_points("xy")])
            )
        elif e.dxftype() == "LINE":
            cross.append(
                sh.LineString(
                    [(v.x / 1000, v.y / 1000) for v in (e.dxf.start, e.dxf.end)]
                )
            )
        else:
            raise ValueError("Unexpected CAD opening element")
    require(
        len(zones) == len(expected) and len(cross) == 2 * len(expected),
        "CAD opening inventory",
    )

    def match(pool, p):
        sel = [i for i, q in enumerate(pool) if sh.hausdorff_distance(p, q) < 0.00001]
        require(len(sel) == 1, "CAD location of paired opening")
        del pool[sel[0]]

    for p in expected:
        match(zones, p)
        pts = list(p.exterior.coords)
        for j in range(2):
            match(cross, sh.LineString([pts[j], pts[j + 2]]))


def verify(path, source, native, plan, capture, fields):
    model = ifcopenshell.open(str(path))
    angles = {
        round(math.degrees(math.atan2(*ctx.TrueNorth.DirectionRatios[:2])), 9)
        for ctx in model.by_type(
            "IfcGeometricRepresentationContext", include_subtypes=False
        )
        if ctx.TrueNorth
    }
    require(len(angles) == 1, "Unclear north for wall openings")
    cfg = geom.settings()
    cfg.set("use-world-coords", True)
    pieces = walls(native)
    rooms = {r["cell"]: k for k, r in source["rooms"].items() if "cell" in r}
    elements = {v["mark"]: v for v in native["elements"]}
    marks = defaultdict(list)
    checks = {}
    for idx, pair in enumerate(plan["reserved_openings"], 1):
        require(
            pair["status"] == "aligned"
            and pair["transfer_credit"] is False
            and pair["construction_approved"] is False
            and len(set(pair["cells"]))
            == len(set(pair["hosts"]))
            == len(set(pair["openings"]))
            == 2,
            "Pair scope",
        )
        leaves = []
        lines = []
        for key, guid, host in zip(
            pair["cells"], pair["openings"], pair["hosts"], strict=True
        ):
            p, base, top, mark = body(cfg, model, guid, host, next(iter(angles)))
            w, d = leaf(pieces, p, base, top)
            k = rooms[key]
            number = plan["room_numbers"][k]
            (r,) = [
                r
                for r in native["enclosures"]
                if r["kind"] == "Room" and r["number"] == number
            ]
            (loop,) = r["loops"]
            boundary = sh.Polygon([pt[:2] for edge in loop for pt in edge[:-1]])
            require(
                abs(boundary.boundary.intersection(p.buffer(0.00001)).length - w)
                < 0.0001
                and abs(r["level_m"] - base) < 0.0001,
                "Opening frontage",
            )
            duties = []
            for tag, node in source["nodes"].items():
                if node.get("room") != k or node["kind"] != "terminal":
                    continue
                e = elements[tag]
                (port,) = e["connectors"]
                require(
                    boundary.contains(sh.Point(*e["origin_m"][:2]))
                    and port["flow_m3h"] > 0
                    and port["direction"] in ("In", "Out"),
                    "Terminal location or flow",
                )
                duties.append(
                    port["flow_m3h"] * (1 if port["direction"] == "In" else -1)
                )
            require(
                duties and abs(sum(duties)) <= 0.01, "Unverified transfer at " + number
            )
            require(mark not in checks, "Duplicate wall opening")
            lines.append(
                [str(idx), number, mark]
                + [f"{v * 1000:.1f}" for v in (w, top - base, d, d)]
            )
            checks[mark] = dict(
                room=number,
                width_m=w,
                height_m=top - base,
                depth_m=d,
                net_m3h=sum(duties),
            )
            leaves.append((p, base, top))
        a, b = [v[0] for v in leaves]
        hull = a.union(b).minimum_rotated_rectangle
        gap = a.distance(b)
        require(
            gap > 0.02
            and abs(gap - pair["cavity_m"]) < 1e-5
            and sh.hausdorff_distance(hull, sh.from_wkt(pair["wkt"])) < 1e-5,
            "Opening gap or extent",
        )
        for shape_, lo, hi in pieces:
            if (
                min(hi, *(v[2] for v in leaves)) - max(lo, *(v[1] for v in leaves))
                > 1e-6
            ):
                require(
                    hull.buffer(-0.0001).intersection(shape_).area < 1e-8,
                    "Wall blocks cavity",
                )
        for line in lines:
            row = line + [f"{gap * 1000:.1f}"]
            require(
                sum(fields[j : j + 8] == row for j in range(len(fields) - 7)) == 1,
                "Paired opening report " + line[2],
            )
        marks[pair["floor"]].append(hull)
    for i, floor in enumerate(plan["storeys"], 1):
        cad = ezdxf.readfile(capture / f"sheet-{i:02}/source-export.dxf")
        compare_marks(cad, marks.pop(floor, []))
    require(not marks, "Unaccounted opening level")
    return dict(native_wall_solids=len(pieces), leaves=checks)
