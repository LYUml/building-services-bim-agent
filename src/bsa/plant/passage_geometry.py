"""Verify each traversed space and host in order, independently of route search."""

import shapely as sh

from .sleeve_geometry import opening, section
from .wall_geometry import contacts, partition


def path(ref, rooms):
    keys = [ref["room"], *[step["room"] for step in ref.get("via", [])]]
    walls = [*[step["wall_guid"] for step in ref.get("via", [])], ref["wall_guid"]]
    if any(k not in rooms for k in keys):
        raise ValueError("Missing passage room")
    return [(rooms[k], guid) for k, guid in zip(keys, walls, strict=True)]


def review(tag, line, path, scene, policy):
    """Confirm every segment against surveyed walls and the entire insulated strip."""
    a, b = line["start"], line["end"]
    axis = sh.LineString([a[:2], b[:2]])
    if axis.length <= 1e-5:
        raise ValueError("Missing plan route " + tag)
    radius = section(line) / 2000
    gap = policy["clearance_m"]
    floor = path[0][0]["floor"]
    previous = 0.0
    cuts = []
    for i, (room, guid) in enumerate(path):
        hosts = [w for w in scene if w.get("guid") == guid and w["kind"] == "WALL" and w["floor"] == floor]
        if (
            len(hosts) != 1
            or room["floor"] != floor
            or room.get("ceiling_reserve")
            or room.get("soffit_edge")
        ):
            raise ValueError("Unverified room or service wall at " + tag)
        wall = hosts[0]
        final = i + 1 == len(path)
        if final:
            if not any(contacts(room, [wall])):
                raise ValueError("Unconfirmed exterior wall for " + tag)
        elif not all(partition(p, wall) for p in (room, path[i + 1][0])):
            raise ValueError("Unconfirmed partition at " + tag + " / " + wall["id"])
        core = axis.intersection(wall["p"])
        if core.geom_type != "LineString" or core.length <= 1e-5:
            raise ValueError("Incomplete wall crossing " + tag)
        left, right = sorted(axis.project(sh.Point(p)) for p in (core.coords[0], core.coords[-1]))
        if left - previous <= 1e-5 or right >= axis.length - 1e-5:
            raise ValueError("Invalid host sequence " + tag)
        segment = sh.LineString([axis.interpolate(previous), axis.interpolate(left)])
        coord = room["p"]
        inside = coord.intersection(axis)
        if (
            inside.geom_type != "LineString"
            or abs(inside.length - segment.length) > 1e-5
            or not coord.buffer(1e-5).covers(segment.buffer(radius + gap, cap_style="flat"))
            or min(a[2], b[2]) - radius < room["z"] + policy["free_m"] - 1e-6
            or max(a[2], b[2]) + radius + gap > room["z"] + room["h"] + 1e-6
        ):
            raise ValueError("Pipe outside service band at " + tag + " / " + room["key"])
        c = opening(tag, line, room, wall, policy, axis, core)
        if not final:
            c["next_room"] = path[i + 1][0]["key"]
        cuts.append(c)
        previous = right
    return cuts
