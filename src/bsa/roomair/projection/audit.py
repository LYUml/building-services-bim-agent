"""Recompute circuit duties, placement and screening from remeasured host geometry."""

from collections import Counter
from math import dist

from bsa.field import spaces as field_spaces
from bsa.readback.clearance import Scene
from bsa.readback.footprints import polygon
from bsa.readback.topology import Index

from .. import air_path
from .joints import LIMIT_M, branch


def _allocation(index, mark, kind, reference):
    e = index.elements[mark]
    if not e.box or e.box.kind != kind or e.box.reference != reference:
        raise ValueError("Unexpected equipment allocation: " + mark)
    return e


def _circuit(index, scene, space, room, t, brief):
    """Bind catalogue row to explicit marks. End positions supply the throw geometry."""
    zone = t["key"]
    if space.number != zone or room["id"] != space.uid or t["room"] != space.uid:
        raise ValueError("Reopened room allocation differs: " + zone)
    s = zone[1:]
    device = next(d for d in brief["devices"] if d[0] == t["indoor"])
    if device[1] != t["outdoor"] or device[5] != t["q_lps"] or device[8] != t["diameter_mm"]:
        raise ValueError("Wrong catalogue duty: " + zone)
    indoor = _allocation(index, "U" + s, "split_indoor", device[0])
    supply = _allocation(index, "S" + s, "terminal", t.get("terminal", "TMRA"))
    ret = _allocation(index, "R" + s, "terminal", None)
    sa = branch(index, t, supply=True)
    ra = branch(index, t, supply=False)
    members = [indoor.uid, supply.uid, ret.uid, sa["mark"], ra["mark"]]
    extent = scene.check(space, members, free_m=brief["limits"]["free_m"])
    length = sa["length_m"] + ra["length_m"]
    coords = (*supply.origin_m[:2], *ret.origin_m[:2])
    if dist(coords, t["coords"]) > 2 * LIMIT_M:
        raise ValueError("The terminal layout changed: " + zone)
    # Keep the canonical survey for the sampling grid. Transfer error in a
    # re-meshed boundary must not add or drop a row of grid points.
    shape, _ = polygon(space, z_tolerance_m=LIMIT_M)
    if (
        shape.boundary.hausdorff_distance(field_spaces.polygon(room).boundary) > LIMIT_M
        or abs(space.loops_m[0][0][2] - room["z"]) > LIMIT_M
        or abs(space.height_m - room["h"]) > LIMIT_M
    ):
        raise ValueError("Reopened room boundary or elevation changed: " + zone)
    p = air_path.performance(room, brief, device, coords, terminal=supply.box.reference)
    actual = air_path.hydraulic_path(device, length, brief, terminal=supply.box.reference)
    if max(abs(p["duct_m"] - length), abs(t["duct_m"] - length)) > 2 * LIMIT_M:
        raise ValueError("Measured ducts do not span the terminal allocation: " + zone)
    if abs(t["external_pa"] - actual["external_pa"]) > 0.001:
        raise ValueError("Duct pressure calculation changed: " + zone)
    failures = list(extent.pop("failures"))
    if not p["geometry_screen"]:
        failures.append("throw or coverage screen")
    return dict(
        zone=zone,
        room=space.uid,
        members=members,
        indoor=indoor.box.reference,
        supply=sa,
        return_air=ra,
        clearance=extent,
        failures=failures,
        pressure=actual,
        throw_ratio=p["throw_ratio"],
        coverage=p["coverage"],
        outlets_xy_m=list(coords),
        centre_z_m=indoor.origin_m[2],
        nearest_supply_boundary_m=p["nearest_wall_m"],
        speed_checks=p["speed_checks"],
    )


def check(storey, measured, brief):
    """Check all members once. Broken evidence raises, engineering failures remain reportable."""
    index = Index(measured)
    spaces = {r.uid: r for r in measured.spaces}
    parts = {p.uid: (p.kind, p.source_uid) for p in measured.architecture}
    expected = {p.uid: (p.kind, p.source_uid) for p in storey.model.architecture}
    if (
        measured.frame != storey.model.frame
        or parts != expected
        or spaces.keys() != {r["id"] for r in storey.rooms}
    ):
        raise ValueError("Unexpected floor, survey object or room in readback")
    ids = {e.uid for e in storey.model.elements}
    if (
        ids != index.elements.keys()
        or any(e.uid != e.mark for e in measured.elements)
        or len(index.ports) != 8 * len(spaces)
        or len(index.neighbour) != len(index.ports)
    ):
        raise ValueError("Missing members or incomplete connections on room circuits")
    scene = Scene(measured, tolerance=LIMIT_M)
    results = [
        _circuit(index, scene, spaces[r["id"]], r, t, brief)
        for r, t in zip(storey.rooms, storey.rows, strict=True)
    ]
    failures = [c["zone"] + " " + reason for c in results for reason in c["failures"]]
    failures.extend("Service envelope overlap: " + a + " / " + b for a, b in scene.interferences())
    return dict(
        schema="bsa.indoor-circuits/1",
        frame=measured.frame,
        floor=storey.source_id,
        tolerance_m=LIMIT_M,
        minimum_clear_m=brief["limits"]["free_m"],
        circuits=results,
        members=len(ids),
        ports=len(index.ports),
        joints=len(index.neighbour) // 2,
        architectural_parts=dict(sorted(Counter(p.kind for p in measured.architecture).items())),
        survey_sources=len({p.source_uid for p in measured.architecture}),
        failures=failures,
        design_accepted=False,
        scope="Indoor space allocations, project collars and horizontal runs. No manufacturer's flange, service access, cladding, hangers or outdoor siting verified.",
    )
