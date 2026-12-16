"""Compare surveyed ceiling restrictions to the raw IFC and reopened room outlines."""

from collections import defaultdict
import math

import ifcopenshell
import ifcopenshell.geom as geom
import ifcopenshell.util.shape as shape
import numpy as np
import shapely as sh
from shapely.affinity import rotate

from parity import require


def faces(model):
    settings = geom.settings()
    settings.set(settings.USE_WORLD_COORDS, True)
    sheets = []
    floors = defaultdict(list)
    underside = defaultdict(list)
    for kind in ("IfcCovering", "IfcRoof", "IfcSlab"):
        for obj in model.by_type(kind):
            if not obj.Representation:
                continue
            role = obj.PredefinedType if kind == "IfcCovering" else kind
            if role not in ("FLOORING", "CEILING", "IfcRoof", "IfcSlab"):
                continue
            item = geom.create_shape(settings, obj)
            coords = shape.get_vertices(item.geometry)[shape.get_faces(item.geometry)]
            z = coords[:, :, 2]
            if role == "CEILING" and np.ptp(z) <= 1e-6:
                polygons = sh.polygons(coords[:, :, :2])
                sheets.append((float(z.min()), obj.GlobalId, sh.union_all(polygons)))
                continue
            flat = coords[np.ptp(z, axis=1) <= 1e-6]
            for a, b, c in flat:
                az = float(round((a[2] + b[2] + c[2]) / 3, 6))
                sign = np.cross(b - a, c - a)[2]
                if sign < 0 and role != "FLOORING":
                    underside[az].append(sh.Polygon([a[:2], b[:2], c[:2]]))
                elif sign > 0 and role in ("IfcSlab", "FLOORING"):
                    floors[az].append(sh.Polygon([a[:2], b[:2], c[:2]]))
    return sheets, floors, underside


def inspect_room(room, sheets, floors, underside, north):
    (loop,) = room["loops"]
    area = rotate(
        sh.Polygon([p[:2] for edge in loop for p in edge[:-1]]), -north, origin=(0, 0)
    )
    require(area.is_valid and area.area > 0, "Invalid native ceiling footprint")
    base = room["level_m"]
    hits = [
        (z, g, p)
        for z, g, p in sheets
        if z > base + 1e-6 and p.intersection(area).area > 1e-7
    ]
    if not hits:
        return None
    limit = min(r[0] for r in hits)
    for z, polygons in sorted(underside.items()):
        if z <= base + 1e-6:
            continue
        cover = sh.union_all(polygons)
        if cover.intersection(area).area > 1e-7:
            if z <= limit:
                return None
            require(cover.buffer(2e-6).covers(area), "Incomplete structural soffit")
            top = z
            break
    else:
        raise ValueError("No structural soffit above ceiling")
    below = [p for h, parts in floors.items() if abs(h - base) <= 1e-6 for p in parts]
    require(
        sh.union_all(below).buffer(2e-6).covers(area), "Incomplete native floor support"
    )
    active = [(g, p) for z, g, p in hits if abs(z - limit) <= 1e-6]
    require(
        sh.union_all([p for _, p in active]).buffer(2e-6).covers(area),
        "Incomplete IFC ceiling",
    )
    return dict(
        soffit_m=top,
        depth_m=top - limit,
        basis="survey",
        surfaces=sorted(g for g, _ in active),
    )


def recover(path, source, native, plan):
    """Find the lower ceiling without reading the author's chosen height."""
    model = ifcopenshell.open(str(path))
    north = {
        round(math.degrees(math.atan2(*ctx.TrueNorth.DirectionRatios[:2])), 9)
        for ctx in model.by_type(
            "IfcGeometricRepresentationContext", include_subtypes=False
        )
        if ctx.TrueNorth
    }
    require(len(north) == 1, "Ambiguous IFC north")
    records = faces(model)
    raw = {}
    for key, r in source["rooms"].items():
        if "cell" not in r:
            continue
        (room,) = [
            e
            for e in native["enclosures"]
            if e["kind"] == "Room" and e["number"] == plan["room_numbers"][key]
        ]
        found = inspect_room(room, *records, next(iter(north)))
        ref = plan["room_cells"][key]
        require(ref["cell"] == r["cell"], "Ceiling room binding " + key)
        if not found:
            require("ceiling_reserve" not in ref, "Unexpected surface limit at " + key)
            continue
        item = ref["ceiling_reserve"]
        require(
            sorted(v["guid"] for v in ref["vertical"]["ceiling_limit"]["sources"])
            == found["surfaces"]
            and item["basis"] == found["basis"]
            and all(abs(item[k] - found[k]) < 1e-6 for k in ("soffit_m", "depth_m")),
            "IFC ceiling provenance " + key,
        )
        target = source.get("ceiling_reserves", {}).get(key, found)
        require(
            abs(target["soffit_m"] - found["soffit_m"]) < 1e-6
            and target["depth_m"] >= found["depth_m"] - 1e-6,
            "Ceiling reserve relaxed " + key,
        )
        raw[key] = found
    return raw
