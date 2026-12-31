"""Check survey room polygons and separation lines independently of the authoring frame."""

import math


def separators(level):
    """Split shared spans once. Preserve rings and coordinates for area checks."""
    import shapely as sh

    faces = []
    lines = []
    for room in level["boundaries"]:
        ring = room["ring"]
        if len(ring) < 4 or tuple(ring[0]) != tuple(ring[-1]):
            raise ValueError("Expected a closed surveyed room boundary")
        face = sh.Polygon(ring)
        if not face.is_valid or not face.contains(sh.Point(room["seed"])):
            raise ValueError("Check room polygon and interior seed")
        faces.append(face)
        lines.extend((tuple(a), tuple(b)) for a, b in zip(ring, ring[1:]))
    if not faces:
        return [], False
    tree = sh.STRtree(faces)
    for i, p in enumerate(faces):
        for j in tree.query(p, predicate="intersects"):
            if j <= i:
                continue
            if not p.touches(faces[j]):
                keys = [level["boundaries"][k].get("key", str(k)) for k in (i, j)]
                raise ValueError("Overlapping room interiors " + str(keys))
    network = sh.node(sh.MultiLineString(lines))
    spans = []
    for line in sh.get_parts(network):
        spans.extend(
            tuple(sorted((a, b))) for a, b in zip(line.coords, list(line.coords)[1:])
        )
    if not spans or len(set(spans)) != len(spans):
        raise ValueError("Missing or repeated separation after splitting boundaries")
    if not network.equals(sh.MultiLineString(lines)):
        raise ValueError("Splitting would change the surveyed room boundaries")
    return sorted(spans), sorted(spans) != sorted(tuple(sorted(pair)) for pair in lines)


def enclosures(levels, observed):
    """Compare every surveyed polygon with the actual second-open room geometry."""
    import shapely as sh

    targets = {r["key"]: (lv["z"], r) for lv in levels for r in lv["boundaries"]}
    rows = [r for r in observed if r.get("kind") == "Room"]
    if (
        len(targets) != sum(len(lv["boundaries"]) for lv in levels)
        or len(rows) != len(targets)
        or {r.get("number") for r in rows} != targets.keys()
        or len({r.get("uid") for r in rows}) != len(rows)
    ):
        raise ValueError("Reopened enclosure inventory")
    per_room = {}
    for row in rows:
        key = row["number"]
        z, design = targets[key]
        loops = row.get("loops", [])
        if (
            "unavailable" in row
            or not row.get("uid")
            or len(loops) != 1
            or len(loops[0]) < 3
            or not row.get("origin_m")
            or not abs(row.get("level_m", math.inf) - z) < 1e-5
        ):
            raise ValueError("Unverified room boundary " + key)
        edges = loops[0]
        if any(len(s) < 2 for s in edges) or any(
            math.dist(a[-1], b[0]) > 1e-5 for a, b in zip(edges, edges[1:] + edges[:1])
        ):
            raise ValueError("Open room boundary " + key)
        original = sh.Polygon(design["ring"])
        actual = sh.Polygon([p[:2] for e in edges for p in e[:-1]])
        if (
            not actual.is_valid
            or not actual.contains(sh.Point(row["origin_m"][:2]))
            or not actual.contains(sh.Point(design["seed"]))
            or not math.isclose(
                original.area, row["area_m2"], abs_tol=0.01, rel_tol=0.001
            )
            or not actual.boundary.hausdorff_distance(original.boundary) < 1e-5
        ):
            raise ValueError("Reopened room outline or area changed at " + key)
        per_room[key] = dict(id=row["id"], area_m2=row["area_m2"], segments=len(edges))
    return per_room
