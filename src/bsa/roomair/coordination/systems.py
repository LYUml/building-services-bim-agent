"""Join room circuits and new air branches without coalescing their connectors."""

from dataclasses import replace
from math import dist, isclose

from bsa.readback.primitives import ensure_writable

from .bodies import TOL


def assemble(occ, supply):
    floor = occ.floor.model
    if supply.frame != occ.frame or not supply.elements:
        raise ValueError("Supply coordinates differ from the occupied level")
    occ.scope.check_references(supply)
    # The survey view already includes the original wall cuts for doors and windows.
    # Retain those parts once. Do not overlay the route model's full-height references.
    seen = {s.uid for s in floor.spaces}
    extra = tuple(s for s in supply.spaces if s.uid not in seen)
    return replace(floor, spaces=floor.spaces + extra, elements=floor.elements + supply.elements)


def split(occ, measured):
    spaces = {s.uid for s in occ.floor.model.spaces}
    fixed = replace(
        measured,
        spaces=tuple(s for s in measured.spaces if s.uid in spaces),
        elements=tuple(e for e in measured.elements if e.uid in occ.fixed),
    )
    supply = replace(
        measured,
        spaces=tuple(s for s in measured.spaces if s.uid in occ.scope.rooms),
        elements=tuple(e for e in measured.elements if e.uid not in occ.fixed),
    )
    return fixed, supply


def _systems(supply):
    index = ensure_writable(supply)
    if len(index.neighbour) != len(index.ports):
        raise ValueError("Unconnected supply port")
    systems = {}
    for e in supply.elements:
        if not e.ports or not e.ports[0].system or e.uid != e.mark:
            raise ValueError("Every supply object needs a unique mark and system")
        net = e.ports[0].system
        if any(p.system != net or p.service != "supply_air" for p in e.ports):
            raise ValueError("Mixed supply systems at " + e.uid)
        systems.setdefault(net, set()).add(e.uid)
    for key, members in systems.items():
        if key not in members or index.elements[key].role != "equipment":
            raise ValueError("Unidentified source " + key)
        seen = set()
        stack = [key]
        joints = 0
        while stack:
            uid = stack.pop()
            if uid in seen:
                continue
            seen.add(uid)
            for p in index.elements[uid].ports:
                joints += 1
                stack.append(index.neighbour[uid, p.id][0])
        if members != seen or joints != 2 * (len(members) - 1):
            raise ValueError("Expected one connected supply tree per feed " + key)
    return systems


def _host(occ, e, source):
    scope = occ.scope
    size = scope.inputs.connections["source_box_m" if source else "terminal_box_m"]
    if (
        len(e.ports) != 1
        or not e.box
        or e.box.kind != e.role
        or dist(e.box.size_m, size) > TOL
        or e.ports[0].id != ("out" if source else "in")
    ):
        raise ValueError("Wrong supply connection or reservation " + e.uid)
    extent = occ.shape(e)
    rooms = [room for room in scope.rooms.values() if room.p.covers(extent.footprint)]
    if len(rooms) != 1:
        raise ValueError("A connection box must fit one measured room " + e.uid)
    room = rooms[0]
    if source:
        if room.kind not in scope.inputs.service["source_kinds"]:
            raise ValueError("Supply source outside the designated rooms " + e.uid)
    elif room.id not in scope.duties:
        raise ValueError("Terminal outside the served rooms " + e.uid)
    return room.id


def duties(occ, supply):
    """Build the air brief from the room schedule, never the observed terminal flows."""
    networks = _systems(supply)
    usage = {name: {} for name in networks}
    sources = {}
    served = {}
    keys = {r["id"]: r["key"] for r in occ.floor.rooms}
    feeds = occ.brief.get("_intake", {}).get("zones")
    for e in supply.elements:
        if e.role == "equipment":
            if e.ports[0].system != e.uid:
                raise ValueError("Multiple sources on one air tree")
            sources[e.uid] = _host(occ, e, True)
        elif e.role == "terminal":
            room = _host(occ, e, False)
            if room in served:
                raise ValueError("Duplicate supply to " + room)
            key = keys[room]
            q = occ.scope.duties[room]
            if feeds is not None and (
                key not in feeds or not isclose(feeds[key]["flow_l_s"], q, abs_tol=1e-6)
            ):
                raise ValueError("Annual outdoor airflow differs from the routed duty " + key)
            system = e.ports[0].system
            usage[system][e.uid] = q
            served[room] = dict(room=room, zone=key, source=system, terminal=e.uid, flow_l_s=q)
        elif e.role not in ("duct", "fitting"):
            raise ValueError("Unsupported supply asset " + e.uid)
    if served.keys() != occ.scope.duties.keys() or not usage or not all(usage.values()):
        raise ValueError("Every supply tree needs a load and every served room needs one terminal")
    branches = [dict(supply=dict(mark=k, port="out"), terminal_duties_l_s=usage[k]) for k in sorted(usage)]
    brief = dict(
        occ.floor.duties,
        basis=occ.floor.duties["basis"] + " " + occ.scope.inputs.service["source"],
        branches=occ.floor.duties["branches"] + branches,
        joint_tolerance_m=1e-6,
        size_tolerance_m=1e-7,
        flow_tolerance_l_s=1e-6,
    )
    return brief, dict(
        source_rooms=sources,
        deliveries=[served[k] for k in sorted(served)],
        annual_flow_checked=feeds is not None,
    )
