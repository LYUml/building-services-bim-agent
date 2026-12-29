"""Surveyed wall slicing with explicit opening cuts for native and exchange views."""

import shapely as sh

from bsa.field import spaces


def loops(p):
    q = sh.orient_polygons(sh.remove_repeated_points(p.simplify(0.003), 0.002))
    if q.is_empty or not q.is_valid or abs(q.area - p.area) > 0.01 * p.area + 0.002:
        raise ValueError("Review boundary")
    return [sh.get_coordinates(r).tolist() for r in (q.exterior, *q.interiors)]


def _wall_rings(p):
    rings = loops(p)
    solid = sh.Polygon(rings[0], rings[1:])
    if solid.minimum_clearance < 0.002 - 1e-8 or solid.symmetric_difference(p).area > 1e-7:
        raise ValueError("Review narrow edges at adjacent wall openings")
    return rings


def _wall_columns(outline, z, top, cuts):
    """Do not project a window jamb through a service opening above it."""
    cuts = list(cuts)
    try:
        return list(_wall_fragments(outline, z, top, cuts))
    except ValueError:
        # Keep the entire clear lintel in one solid. A seam halfway up it
        # can leave a sub-tolerance segment at the end of a readback ray.
        low = z
        groups = []
        batch = []
        end = z
        for cut in sorted(cuts, key=lambda row: row["z"]):
            if cut["z"] >= top or cut["z"] + cut["h"] <= z:
                continue
            if batch and cut["z"] - end >= 0.002:
                groups.append((low, end, batch))
                groups.append((end, cut["z"], []))
                low = cut["z"]
                batch = []
            batch.append(cut)
            end = max(end, cut["z"] + cut["h"])
        if not groups:
            raise
        groups.append((low, top, batch))
        return [row for base, cap, group in groups for row in _wall_fragments(outline, base, cap, group)]


def _wall_fragments(outline, z, top, cuts):
    """Resolve close elevations locally without discarding a whole wall band.

    Each fragment carries only the vertical voids that actually cover it.
    Overlapping footprints may have several openings above one another.
    """
    parts = [(outline, ())]
    for cut in cuts:
        lo, hi = max(z, cut["z"]), min(top, cut["z"] + cut["h"])
        if hi <= lo:
            continue
        frame = cut["p"].buffer(0.002, join_style="mitre")
        updated = []
        for polygon, voids in parts:
            overlap = polygon.intersection(frame)
            if overlap.area < 1e-10:
                updated.append((polygon, voids))
                continue
            for shape, spans in (
                (polygon.difference(frame), voids),
                (overlap, (*voids, (lo, hi))),
            ):
                for p in sh.get_parts(shape):
                    if p.geom_type == "Polygon" and p.area > 1e-10:
                        updated.append((p, spans))
        parts = updated
    for p, voids in parts:
        bottom = z
        for low, high in sorted(voids) + [(top, top)]:
            if low > bottom + 1e-8:
                if low - bottom < 0.002:
                    raise ValueError("Review thin wall material between openings")
                yield dict(z=bottom, h=low - bottom, rings=_wall_rings(p))
            bottom = max(bottom, high)


def sections(els, *, reference=False):
    """Keep source identity and opening extents in the portable coordination profile."""
    openings = [e for e in els if e["category"] == "opening"]
    for e in els:
        name = e["kind"].replace("ENTRANCE_DOOR", "DOOR")
        if reference and name in ("COLUMN", "RAILING", "WINDOW", "DOOR", "STAIRS"):
            p = e["p"]
            rings = [list(r.coords) for r in (p.exterior, *p.interiors)]
            yield e, name, dict(z=e["z"], h=e["h"], rings=rings)
            continue
        if name not in ("WALL", "WINDOW", "DOOR", "COLUMN"):
            continue
        z = e["z"]
        top = z + e["h"]
        cuts = [o for o in openings if name == "WALL" and o["p"].intersects(e["p"])]
        zs = sorted(
            {
                z,
                top,
                *[h for o in cuts for h in (o["z"], o["z"] + o["h"]) if z < h < top],
            }
        )
        if cuts and any(high - low < 0.002 for low, high in zip(zs, zs[1:])):
            for section in _wall_columns(e["p"], z, top, cuts):
                yield e, name, section
            continue
        for low, high in zip(zs, zs[1:]):
            shape = e["p"]
            for o in cuts:
                if o["z"] <= (low + high) * 0.5 <= o["z"] + o["h"]:
                    shape = shape.difference(o["p"].buffer(0.002, join_style="mitre"))
            if name in ("DOOR", "WINDOW"):
                # Slim infill at each opening so the host shows the separate frames.
                shape = shape.difference(shape.buffer(-0.032, join_style="mitre"))
            for p in sh.get_parts(shape):
                if p.geom_type != "Polygon" or p.area <= 1e-10:
                    continue
                if not reference and not cuts and p.area < 0.0005:
                    continue
                if reference:
                    rings = [list(r.coords) for r in (p.exterior, *p.interiors)]
                else:
                    rings = _wall_rings(p) if cuts else loops(p)
                yield e, name, dict(z=low, h=high - low, rings=rings)


def context(level, els):
    bounds = []
    for r in level["rooms"]:
        p = spaces.polygon(r)
        bounds.append(
            dict(
                key=r["key"],
                seed=list(spaces.seed(p).coords[0]),
                h=r["h"],
                kind=r["kind"],
                ring=loops(p)[0],
            )
        )
    objects = dict(WALL=[], WINDOW=[], DOOR=[], COLUMN=[])
    for _, name, section in sections(els):
        objects[name].append(section)
    return dict(h=level["h"], z=level["z"], boundaries=bounds, objects=objects)
