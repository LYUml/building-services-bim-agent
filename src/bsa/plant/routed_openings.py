"""Reserve paired wall cuts and check both leaves in the reopened model."""

import math
import shapely as sh

from bsa.field import spaces
from bsa.split_system.ifc_passages import NOTE, jointly_reserved
from .service_topology import terminal_branches


def reserve(plan, data):
    """Forbid an implied transfer across the opening or any reuse by a new service."""
    links = jointly_reserved(data, {c["cell"] for c in plan["room_cells"].values()})
    evidence = plan["room_cells"]
    markers = {c["cell"]: k for k, c in evidence.items()}
    if not links:
        raise ValueError("Missing paired wall openings")
    totals = {cell: 0.0 for cell in links}
    for mark, duct in terminal_branches(plan).items():
        zone = plan["nodes"][mark]["room"]
        ref = evidence[zone]["cell"]
        if ref in totals:
            run = plan["ducts"][duct]
            totals[ref] += run["q"] * (1 if run["b"] == mark else -1)
    for cell, net in totals.items():
        if abs(net) > 0.01:
            raise ValueError("Unverified air transfer at " + markers[cell])
    kept = {}
    for group in links.values():
        for row in group.values():
            kept[tuple(row["openings"])] = row
    plan["reserved_openings"] = list(kept.values())
    plan["source_pending"].extend(
        dict(reason=NOTE, openings=v["openings"], cells=v["cells"])
        for v in kept.values()
    )
    return [
        dict(
            id="voids-" + str(i),
            kind="WALL_VOID",
            category="separator",
            p=sh.from_wkt(row["wkt"]),
            z=row["z_m"],
            h=row["common_height_m"],
        )
        for i, row in enumerate(kept.values(), 1)
    ]


def context(data, plan, floor):
    """Carve only the two proven source bodies in the architectural context."""
    selected = {
        guid
        for pair in plan.get("reserved_openings", [])
        if pair["floor"] == floor
        for guid in pair["openings"]
    }
    if not selected:
        return data, []
    elements = []
    probes = []
    for row in data["elements"]:
        if row["guid"] not in selected:
            elements.append(row)
            continue
        if row["kind"] != "WALL_VOID" or row["floor"] != floor:
            raise ValueError("Unverified source opening")
        p = sh.from_wkt(row["wkt"])
        width, depth, u, v = spaces.frame(p)
        x, y = p.centroid.coords[0]
        # Revit context expands cutters by 2 mm. Keep the original jamb
        # positions and allow a small overcut through the wall thickness.
        points = []
        for a, b in [(-1, -1), (1, -1), (1, 1), (-1, 1)]:
            across = a * (width / 2 - 0.002)
            normal = b * depth / 2
            points.append((x + u * across + v * normal, y + v * across - u * normal))
        elements.append(dict(row, category="opening", wkt=sh.Polygon(points).wkt))
        probes.append(
            dict(
                probe=row["id"],
                guid=row["guid"],
                centre_m=[x, y, row["z"] + row["h"] / 2],
                opening_m=width,
                depth_m=depth,
                height_m=row["h"],
                along=[u, v],
            )
        )
    if len(probes) != len(selected):
        raise ValueError("Incomplete opening set")
    return dict(data, elements=elements), probes


def verify(plan, survey):
    expected = {
        c["probe"]: c for lv in plan["levels"] for c in lv.get("service_openings", [])
    }
    got = survey.get("service_openings", {})
    if got.keys() != expected.keys() or len(got) != 2 * len(
        plan.get("reserved_openings", [])
    ):
        raise ValueError("Missing paired opening probes")
    for name, v in expected.items():
        depth = v["depth_m"]
        # The bottom of the rectangular void coincides with the base of
        # the wall. The vertical test line includes 10 mm below the wall.
        targets = [
            v["opening_m"],
            v["height_m"] + 0.01,
            0,
            depth,
            depth,
            0,
            depth,
            0,
            0,
            0,
            0,
        ]
        if (
            len(got[name]) != len(targets)
            or not math.dist(got[name], targets) <= 0.0002
        ):
            raise ValueError("Reopened wall cut " + name)
