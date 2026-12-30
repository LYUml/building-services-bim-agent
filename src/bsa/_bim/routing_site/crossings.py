"""Allow a continuous crossing only within a single identified interface."""

from shapely import LineString, Point, box, union_all


def sweep(a, b, radius):
    x, y = a[:2]
    u, v = b[:2]
    return box(min(x, u) - radius, min(y, v) - radius, max(x, u) + radius, max(y, v) + radius)


def crossing(site, left, right, a, b):
    policy = site.brief.layer["crossing"]
    if policy == "none":
        return None
    width = site.brief.radius
    footprint = sweep(a, b, width)
    hits = site.hits(footprint)
    if policy == "open-boundary":
        if not hits and left.p.union(right.p).covers(footprint):
            return dict(penetrations=[], interface="open-boundary")
        return None
    if len(hits) != 1:
        return None
    wall = hits[0]
    if wall.kind != "WALL" or not wall.contains(site.z, width):
        return None
    line = LineString([a[:2], b[:2]])
    cut = line.intersection(wall.p)
    if cut.geom_type != "LineString" or cut.length <= 0 or cut.touches(line):
        return None
    span = sorted(line.project(Point(c)) for c in (cut.coords[0], cut.coords[-1]))
    if span[0] <= width or line.length - span[1] <= width:
        return None
    # A doorway does not make the construction above it a free opening.
    # Require its projection to cover the full width through this wall,
    # with both ends of the reserved path reaching the measured rooms.
    doors = [
        item
        for item in site.doors
        if item.z + item.h < site.z - width
        and item.p.intersects(left.p)
        and item.p.intersects(right.p)
        and item.p.covers(wall.p.intersection(footprint))
        and union_all([left.p, right.p, item.p]).covers(footprint)
    ]
    if len(doors) != 1:
        return None
    door = doors[0]
    # Maximum symmetric transverse width within this door projection at
    # the wall. The distance never counts space beyond the room interface.
    inner = width
    outer = max(door.p.bounds[2] - door.p.bounds[0], door.p.bounds[3] - door.p.bounds[1])
    x, y = a[:2]
    u, v = b[:2]
    for _ in range(30):
        half = (inner + outer) / 2
        strip = box(x - half, y, x + half, v) if x == u else box(x, y - half, u, y + half)
        if door.p.covers(wall.p.intersection(strip)):
            inner = half
        else:
            outer = half
    return dict(
        penetrations=[wall.id],
        interface="proposed-sleeve",
        penetration_opening=door.id,
        wall_span_m=span,
        clear_width_m=2 * inner,
        door_head_clearance_m=site.z - width - (door.z + door.h),
    )
