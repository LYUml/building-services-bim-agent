"""Keep survey coordinates in Revit shared space without straightening oblique walls."""

from copy import deepcopy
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


def headings(levels):
    for lv in levels:
        for room in lv["boundaries"]:
            ring = room["ring"]
            for (x, y), (u, v) in zip(ring, ring[1:]):
                yield math.degrees(math.atan2(v - y, u - x))


def rotation(levels, connections):
    """Rotate the internal project about the survey origin only for near-axis separators."""
    walls = set(headings(levels))
    if not any(1e-10 < abs(math.remainder(a, 45)) <= 0.2 for a in walls):
        return 0.0
    axes = set(walls)
    for line in connections:
        x, y, _ = line["start"]
        u, v, _ = line["end"]
        if (u, v) != (x, y):
            axes.add(math.degrees(math.atan2(v - y, u - x)))
    # Keep the new frame clear of the 0.2 degree warning band, including
    # runs which were exactly on an axis. Use a modest additional margin.
    for step in range(1, 226):
        for sign in (1, -1):
            offset = sign * step / 10
            if all(abs(math.remainder(a + offset, 45)) >= 0.25 for a in axes):
                return math.radians(offset)
    raise ValueError(
        "Survey has no clear project axis. Review the original separation lines."
    )


def turn(p, angle):
    x, y, *tail = p
    c, s = math.cos(angle), math.sin(angle)
    return [x * c - y * s, x * s + y * c, *tail]


def internal(job):
    """Only transform project geometry. Connector and RFA dimensions are family-local."""
    if "levels" not in job:
        return job
    angle = rotation(
        job["levels"], (line for k in ("ducts", "pipes") for line in job[k].values())
    )
    splits = {}
    for i, level in enumerate(job["levels"]):
        segments, changed = separators(level)
        if changed:
            splits[i] = segments
    if not angle and not splits:
        return job
    out = deepcopy(job)
    out["project_angle"] = angle
    for i, segments in splits.items():
        out["levels"][i]["separators"] = [
            [turn(a, angle), turn(b, angle)] for a, b in segments
        ]
    if not angle:
        return out
    for item in out["nodes"].values():
        item["xyz"] = turn(item["xyz"], angle)
        if "label" in item:
            item["label"] = turn(item["label"], angle)
        item["angle"] += angle
    for key in ("ducts", "pipes"):
        for line in out[key].values():
            for point in ("start", "end"):
                line[point] = turn(line[point], angle)
    for level in out["levels"]:
        for room in level["boundaries"]:
            room["ring"] = [turn(p, angle) for p in room["ring"]]
            room["seed"] = turn(room["seed"], angle)
        for pieces in level["objects"].values():
            for piece in pieces:
                piece["rings"] = [
                    [turn(p, angle) for p in ring] for ring in piece["rings"]
                ]
    return out


def verify(levels, angle, frame):
    """Check the saved project basis and every model line in both coordinate systems."""
    expected = ([0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1])
    for p, actual in zip(expected, frame["basis_m"], strict=True):
        if not math.dist(turn(p, -angle), actual) < 1e-8:
            raise ValueError("Reopened project basis differs from the survey")
    remaining = []
    for level in levels:
        z = level["z"]
        spans, _ = separators(level)
        remaining.extend(([x, y, z], [u, v, z]) for (x, y), (u, v) in spans)
    ids = set()
    worst = 0.0
    for edge in frame["edges"]:
        if edge["uid"] in ids or not edge["uid"]:
            raise ValueError("Duplicate room separation line")
        ids.add(edge["uid"])
        a, b = edge["shared_m"]
        for local, shared in zip(edge["internal_m"], (a, b), strict=True):
            if not math.dist(turn(local, -angle), shared) < 1e-7:
                raise ValueError(
                    "Reopened shared coordinates do not match the project basis"
                )
        for i, (p, q) in enumerate(remaining):
            err = min(
                max(math.dist(a, p), math.dist(b, q)),
                max(math.dist(a, q), math.dist(b, p)),
            )
            if err < 1e-5:
                remaining.pop(i)
                worst = max(worst, err)
                break
        else:
            raise ValueError("Unexpected or displaced room separation line")
    if remaining:
        raise ValueError("Missing room separation line")
    return dict(
        project_rotation_deg=math.degrees(angle), edges=len(ids), max_error_m=worst
    )


def note(summary):
    angle = summary["project_rotation_deg"]
    sense = "clockwise" if angle < 0 else "counterclockwise"
    return (
        f"Shared XY follows the survey. Survey to Revit internal XY rotates {abs(angle):.1f} deg "
        f"{sense} about the origin. Checked {summary['edges']} room edges."
    )


def check_note(path, summary):
    import ezdxf

    notes = [e.dxf.text for e in ezdxf.readfile(path).modelspace().query("TEXT")]
    if notes.count(note(summary)) != 1:
        raise ValueError("Reopened survey orientation note")
