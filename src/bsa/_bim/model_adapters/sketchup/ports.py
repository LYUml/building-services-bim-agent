"""Connector group placements and wire profiles. Recover sizes from native edges."""

from math import dist

from ...readback import Port
from ...readback.primitives import transverse
from ...readback.sections import cross, delta, unit
from ...readback.sweep_mesh import polygon
from . import entities as ent
from . import mesh
from .rooms import TOL


def _basis(port):
    x = port.width_axis
    z = port.normal
    if not x and not z:
        return ent.IDENTITY
    z = unit(z) if z else transverse(x)
    y = unit(cross(z, x or transverse(z)))
    return unit(cross(y, z)), y, z


def _wire(shape, size):
    if shape == "oval":
        # Two measured diameters do not determine the corner radii of a flat oval.
        x, y = (s / 2 for s in size)
        return [(0.0, 0.0, 0.0), (-x, 0.0, 0.0), (x, 0.0, 0.0), (0.0, -y, 0.0), (0.0, y, 0.0)], [
            (0, i) for i in range(1, 5)
        ]
    points = [(x, y, 0.0) for x, y in polygon(shape, size)]
    return points, [(i, (i + 1) % len(points)) for i in range(len(points))]


def create(api, view, parent, port, base):
    local = delta(port.origin_m, base) if port.origin_m else ent.ZERO
    obj = ent.group(api, parent, "Port " + port.id, local, _basis(port))
    known = port.origin_m and port.normal and (port.shape == "round" or port.width_axis)
    view.style(obj, "port" if known else "unknown")
    if port.size_m:
        points, edges = _wire(port.shape, port.size_m)
        mesh.fill(api, ent.items(api, obj), points, edges=edges)
    return obj


def attributes(port, peer):
    return dict(
        kind="port",
        id=port.id,
        shape=port.shape,
        service=port.service,
        system=port.system,
        direction=port.direction,
        flow_l_s=port.flow_l_s,
        assigned_l_s=port.assigned_l_s,
        connected=port.connected,
        peer_pid=peer,
        has_size=bool(port.size_m),
        has_origin=bool(port.origin_m),
        has_normal=bool(port.normal),
        has_width=bool(port.width_axis),
    )


def _measure(edges, shape):
    vertices = {p for pair in edges for p in pair}
    if not vertices or shape not in ("round", "rectangular", "oval"):
        raise ValueError("Missing SketchUp port wire or shape")
    x, y, _ = zip(*vertices, strict=True)
    size = (max(x) - min(x),) if shape == "round" else (max(x) - min(x), max(y) - min(y))
    points, expected = _wire(shape, size)
    if len(vertices) != len(points) or len(edges) != len(expected):
        raise ValueError("Broken SketchUp port wire")
    labels = {}
    for vertex in vertices:
        i = min(range(len(points)), key=lambda j: dist(vertex, points[j]))
        if dist(vertex, points[i]) > TOL:
            raise ValueError("SketchUp port wire differs from its local profile")
        labels[vertex] = i
    if {frozenset((labels[a], labels[b])) for a, b in edges} != {frozenset(e) for e in expected}:
        raise ValueError("Broken SketchUp port profile edges")
    return size


def read(api, group, pose, data, identities):
    edges = mesh.only_edges(api, group)
    if bool(edges) != ent.flag(data, "has_size"):
        raise ValueError("Unexpected or missing SketchUp connector wire")
    size = _measure(edges, data["shape"]) if edges else ()
    peer = data["peer_pid"]
    if peer is not None and (type(peer) is not int or peer not in identities):
        raise ValueError("Missing SketchUp peer connector")
    return Port(
        id=data["id"],
        shape=data["shape"],
        service=data["service"],
        system=data["system"],
        direction=data["direction"],
        flow_l_s=data["flow_l_s"],
        assigned_l_s=data["assigned_l_s"],
        connected=data["connected"],
        peers=() if peer is None else (identities[peer],),
        size_m=size,
        origin_m=pose.origin if ent.flag(data, "has_origin") else None,
        normal=pose.basis[2] if ent.flag(data, "has_normal") else None,
        width_axis=pose.basis[0] if ent.flag(data, "has_width") else None,
    )
