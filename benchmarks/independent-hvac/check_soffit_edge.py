"""Independently recover a perimeter soffit gap and its exclusion volume."""

import math

import ezdxf
import ifcopenshell
import shapely as sh
from shapely.affinity import rotate

from check_ceiling_surfaces import faces
from parity import require


def local(p, north):
    return sh.set_precision(rotate(p, -north, origin=(0, 0)), 1e-6)


def recover(room, records, north, clearance):
    (loop,) = room["loops"]
    area = local(sh.Polygon([p[:2] for side in loop for p in side[:-1]]), north)
    sheets, floors, tops = records
    z = room["level_m"]
    floor = sh.union_all(
        [p for h, parts in floors.items() if abs(h - z) < 1e-6 for p in parts],
        grid_size=1e-6,
    )
    require(floor.covers(area), "Incomplete IFC room floor")
    top, slab = next(
        (h, sh.union_all(parts, grid_size=1e-6))
        for h, parts in sorted(tops.items())
        if h > z + 1e-6 and any(p.intersection(area).area > 1e-8 for p in parts)
    )
    require(
        not any(
            z < h < top and face.intersection(area).area > 1e-8 for h, _, face in sheets
        ),
        "Separate ceiling",
    )
    gap = sh.difference(area, slab, grid_size=1e-6)
    require(
        isinstance(gap, sh.Polygon) and not gap.is_empty and not gap.interiors,
        "Not one soffit strip",
    )
    # An independent rectangularity check using perimeter and area.
    half = gap.length / 2
    length = (half + math.sqrt(max(0, half * half - 4 * gap.area))) / 2
    width = gap.area / length
    require(
        width <= clearance + 1e-9
        and abs(gap.minimum_rotated_rectangle.area - gap.area) < 1e-9
        and area.boundary.intersection(gap.boundary).length >= length - 1e-6
        and not gap.intersects(area.buffer(-clearance - 1e-6)),
        "Unsupported soffit gap",
    )
    keep = area.intersection(gap.buffer(clearance, join_style="mitre"))
    return gap, keep, z, top, length, width


def extents(native, source):
    access = {}
    diameters = {}
    for groups in source.get("services", {}).values():
        for kind, g in groups.items():
            access[g["target"]] = g["access_m"]
            for k in ("C",) if kind == "drain" else ("L", "G"):
                dim = g[k]
                diameters[dim["mark"]] = max(
                    48.0, dim["od_mm"] + 2 * dim["insulation_mm"]
                )
    for item in native["elements"]:
        if "service_body" in item:
            pts = item["service_body"]["vertices_m"]
            poly = sh.MultiPoint([q[:2] for q in pts]).convex_hull
            if item["mark"] in access:
                poly = poly.buffer(access[item["mark"]], join_style="mitre")
            lo = min(v[2] for v in pts)
            hi = max(v[2] for v in pts)
        else:
            a, b = [p["origin_m"] for p in item["connectors"]]
            r = max(item["diameter_mm"], diameters.get(item["mark"], 0)) / 2000
            dx, dy = b[0] - a[0], b[1] - a[1]
            span = math.hypot(dx, dy)
            if span > 1e-6:
                poly = sh.Polygon(
                    [
                        (v[0] + s * dy * r / span, v[1] - s * dx * r / span)
                        for v, s in [(a, 1), (b, 1), (b, -1), (a, -1)]
                    ]
                )
            else:
                poly = sh.Point(a[:2]).buffer(r)
            lo, hi = min(a[2], b[2]) - r, max(a[2], b[2]) + r
        yield item["mark"], poly, lo, hi
    for item in native.get("access_zones", []):
        yield (
            item["mark"],
            sh.Polygon([v[:2] for v in item["upper"]]),
            item["lower"][0][2],
            item["upper"][0][2],
        )


def verify(model, source, native, plan, capture, issue, fields):
    m = ifcopenshell.open(str(model))
    records = faces(m)
    (north,) = {
        round(math.degrees(math.atan2(*ctx.TrueNorth.DirectionRatios[:2])), 9)
        for ctx in m.by_type(
            "IfcGeometricRepresentationContext", include_subtypes=False
        )
        if ctx.TrueNorth
    }
    keys = {k for k, r in source["rooms"].items() if r.get("soffit") == "reserve_edge"}
    items = native["soffit_edges"]
    checked = issue["native_review"]["soffit_edges"]
    require(
        keys == checked.keys() == plan["soffit_edges"].keys()
        and len(items) == len(keys) > 0,
        "Soffit edge inventory",
    )
    cad = {}
    for idx, storey in enumerate(plan["storeys"], 1):
        doc = ezdxf.readfile(capture / f"sheet-{idx:02}/source-export.dxf")
        cad[storey] = []
        for entity in doc.modelspace().query('*[layer=="H-EDGE"]'):
            require(
                entity.dxftype() == "LWPOLYLINE"
                and entity.closed
                and not entity.has_arc,
                "Edge polyline",
            )
            cad[storey].append(
                local(
                    sh.Polygon(
                        [(x / 1000, y / 1000) for x, y in entity.get_points("xy")]
                    ),
                    north,
                )
            )
    result = {}
    parts = list(extents(native, source))
    for key in sorted(keys):
        number = plan["room_numbers"][key]
        (room,) = [
            r
            for r in native["enclosures"]
            if r["kind"] == "Room" and r["number"] == number
        ]
        clearance = source["clearance"]["clearance_m"]
        gap, keep, z, top, length, width = recover(room, records, north, clearance)
        record = checked[key]
        ref = plan["soffit_edges"][key]
        meta = plan["room_cells"][key]
        require(
            meta["vertical"]["status"] == record["status"] == ref["status"] == "review"
            and not meta["vertical"]["soffit"]["complete"]
            and local(sh.from_wkt(ref["strip_wkt"]), north)
            .symmetric_difference(gap)
            .area
            < 1e-8
            and local(sh.from_wkt(ref["wkt"]), north).symmetric_difference(keep).area
            < 1e-8,
            "Missing soffit hold or altered shape",
        )
        (block,) = [r for r in items if r["id"] == record["id"]]
        require(
            block["name"] == block["mark"] == record["mark"] == ref["mark"]
            and abs(keep.area * (top - z) - block["volume_m3"]) < 1e-7,
            "Soffit reserve volume",
        )
        for side, h in (("lower", z), ("upper", top)):
            face = local(sh.Polygon([v[:2] for v in block[side]]), north)
            require(
                face.symmetric_difference(keep).area < 1e-8
                and all(abs(v[2] - h) < 1e-6 for v in block[side]),
                "Soffit reserve location",
            )
        polygons = cad[meta["storey"]]
        (idx,) = [
            i
            for i, p in enumerate(polygons)
            if p.symmetric_difference(keep).area < 1e-8
        ]
        polygons.pop(idx)
        edges = rotate(gap, north, origin=(0, 0))
        zone = rotate(keep, north, origin=(0, 0))
        distances = {}
        for tag, poly, a, b in parts:
            if a >= top or b <= z:
                continue
            distances[tag] = poly.distance(edges)
            require(
                distances[tag] >= clearance - 1e-5
                and zone.intersection(poly).area <= 1e-7,
                "Service in soffit strip " + tag,
            )
        d = min(distances.values())
        near = record["nearest"]
        require(
            abs(distances[near] - d) < 1e-5 and abs(d - record["distance_m"]) < 1e-5,
            "Closest service to edge",
        )
        row = [
            number,
            f"{1000 * length:.2f}",
            f"{1000 * width:.2f}",
            f"{1000 * clearance:.1f}",
            near,
            f"{1000 * d:.1f}",
            "Review",
        ]
        require(
            sum(fields[i : i + len(row)] == row for i in range(len(fields))) == 1,
            "Soffit schedule " + key,
        )
        result[key] = dict(
            gap_m2=gap.area,
            length_m=length,
            width_m=width,
            nearest=near,
            distance_m=d,
            status="review",
        )
    require(not any(cad.values()), "Unexpected edge polylines")
    return result
