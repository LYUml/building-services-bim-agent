"""Compare a projected room set and terminal insertions to a separate architectural survey."""

from collections import Counter
from math import isclose

from .footprints import polygon

# File comparison tolerances, not construction clearance requirements.
BINDING_M = 0.001
LEVEL_M = 0.0005


def _bind(model, context):
    if model.frame != context.frame:
        raise ValueError("Floor context frame differs from the selected model")
    rooms = {r.uid: r for r in model.spaces}
    if rooms.keys() != {r.uid for r in context.rooms}:
        raise ValueError("Floor context and model must cover the same room identifiers")
    max_offset = 0.0
    for reference in context.rooms:
        room = rooms[reference.uid]
        a, _ = polygon(reference)
        b, _ = polygon(room, z_tolerance_m=0.0001)
        offset = max(
            abs(reference.loops_m[0][0][2] - room.loops_m[0][0][2]), a.boundary.hausdorff_distance(b.boundary)
        )
        if (
            offset > BINDING_M
            or len(a.interiors) != len(b.interiors)
            or room.number != reference.number
            or a.symmetric_difference(b).area > BINDING_M * max(a.length, b.length)
        ):
            raise ValueError("Floor context room geometry or number differs: " + room.uid)
        max_offset = max(max_offset, offset)
    return max_offset


def _terminal(item, host, tree, faces):
    from shapely import Point

    entry = dict(uid=item.uid, mark=item.mark, recorded_host=host, origin_m=item.origin_m)
    if item.origin_m is None:
        return dict(entry, status="pending", reason="missing_insertion", surfaces=[])
    point = Point(item.origin_m[:2])
    candidates = []
    for k in sorted(tree.query(point, predicate="dwithin", distance=LEVEL_M)):
        face = faces[k]
        z = face.loops_m[0][0][2]
        candidates.append(dict(face=face.uid, host=face.host_uid, level_m=z, delta_m=item.origin_m[2] - z))
    same = [row for row in candidates if host is None or row["host"] == host]
    aligned = [row for row in same if isclose(row["delta_m"], 0.0, abs_tol=LEVEL_M)]
    if not candidates:
        status, reason = "pending", "no_covering_soffit"
    elif not same:
        status, reason = "conflict", "different_recorded_host"
    elif not aligned:
        status, reason = "conflict", "different_elevation"
    elif len(aligned) > 1:
        status, reason = "pending", "ambiguous_coverage"
    else:
        status, reason = "aligned", "recorded_host" if host else "geometry_only"
    return dict(entry, status=status, reason=reason, surfaces=candidates)


def check(model, context):
    from shapely import STRtree

    error = _bind(model, context)
    terminals = {e.uid: e for e in model.elements if e.role == "terminal"}
    if model.elements and context.terminal_hosts.keys() - terminals.keys():
        raise ValueError("Floor context refers to different model terminals")
    records = []
    if context.soffits:
        tree = STRtree([polygon(item, z_tolerance_m=LEVEL_M)[0] for item in context.soffits])
        records = [
            _terminal(terminals[k], context.terminal_hosts.get(k), tree, context.soffits)
            for k in sorted(terminals)
        ]
    return dict(
        schema="bsa.floor-review/1",
        source_sha256=context.source_sha256,
        basis=context.basis,
        rooms=len(context.rooms),
        max_room_offset_m=error,
        room_limit_m=BINDING_M,
        openings=dict(sorted(Counter(row.kind for row in context.openings).items())),
        soffits=len(context.soffits),
        level_limit_m=LEVEL_M,
        terminals=records,
        alignment=dict(sorted(Counter(row["status"] for row in records).items())),
        scope="Opening symbols use nominal widths about recorded insertion points. Soffit alignment alone does not prove hosting, airflow coverage or installation clearance.",
        design_accepted=False,
    )


def decisions(review):
    return [(item["uid"], item["status"], item["reason"]) for item in review["terminals"]]
