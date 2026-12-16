"""Reconcile opposed, unfilled wall cuts for coordination in a surveyed IFC.

No element relationship, thermal zone, wall penetration or air path is
inferred. Both source voids and the cavity remain reserved for services.
"""

from collections import Counter
import math

import shapely as sh
from shapely import affinity

from . import ifc_section, ifc_voids


TOL = ifc_voids.TOL
NOTE = "Paired wall cuts. Check infill, cavity, access, fire, acoustics and ventilation. No transfer credit."


def opposed(a, b):
    """Return aligned parallel leaves. Do not bridge an arbitrary space."""
    if a.distance(b) <= TOL:
        return None
    hull = a.union(b).convex_hull
    rect = hull.minimum_rotated_rectangle
    if abs(hull.area - rect.area) > 1e-5:
        return None
    lengths = [
        math.dist(p, q)
        for p, q in zip(list(rect.exterior.coords)[:2], list(rect.exterior.coords)[1:3])
    ]
    width, depth = max(lengths), min(lengths)
    gap = a.distance(b)
    if width <= depth or gap <= 0.02 + TOL or gap > min(a.area, b.area) / width + TOL:
        return None
    # Each bounding rectangle must reach across the entire common width.
    for face in (a, b):
        if (
            abs(face.length / 2 - width - face.area / width) > 1e-5
            or abs((face.minimum_rotated_rectangle.area - face.area)) > 1e-5
        ):
            return None
    if abs(depth - (gap + (a.area + b.area) / width)) > 1e-5:
        return None
    return rect, width, depth, gap


def match_cells(section, entries, shape, width):
    ends = []
    for _, v, face in entries:
        candidates = [
            c
            for c in section["cells"]
            if v["host"] in c["walls"]
            and abs(
                sh.from_wkt(c["wkt"]).boundary.intersection(face.buffer(0.00001)).length
                - width
            )
            < 0.0001
        ]
        if len(candidates) != 1:
            raise ValueError("Ambiguous room frontage")
        ends.append(candidates[0])
    ids = {c["id"] for c in ends}
    near = {
        c["id"]
        for c in section["cells"]
        if sh.from_wkt(c["wkt"]).distance(shape) <= TOL
    }
    if len(ids) != 2 or near != ids:
        raise ValueError("Disputed section contacts")
    return ends


def clear(data, section, rect, z0, z1, entries):
    exclude = {s for g, v, _ in entries for s in (g, v["host"])}
    for g, v in data["void_review"].items():
        if g in exclude:
            continue
        if "wkt" not in v or "z" not in v or "h" not in v:
            raise ValueError("Unlocated opening " + g)
        if (
            min(z1, v["z"] + v["h"]) > max(z0, v["z"])
            and rect.distance(sh.from_wkt(v["wkt"])) <= TOL
        ):
            raise ValueError("Conflicting opening " + g)
    core = rect.buffer(-0.00001)
    for r in data["elements"]:
        if r["guid"] in exclude or max(r["z"], z0) >= min(r["z"] + r["h"], z1):
            continue
        if core.intersects(sh.from_wkt(r["wkt"])):
            raise ValueError("Possible obstruction " + r["guid"])
    for r in [*section["walls"], *section["openings"]]:
        if r["guid"] not in exclude and core.intersects(sh.from_wkt(r["wkt"])):
            raise ValueError("Obstruction at section " + r["guid"])


def verify_mesh(model, gross, net, rotation, entry, cut, box):
    """Check the source solid and both representations at the actual survey cut."""
    guid, record, p = entry
    obj = model.by_guid(guid)
    host = model.by_guid(record["host"])
    if (
        obj.HasFillings
        or len(obj.VoidsElements) != 1
        or obj.VoidsElements[0].RelatingBuildingElement != host
    ):
        raise ValueError("Changed opening relationship " + guid)
    body = ifc_section.geometry(
        gross, obj, representation=model.by_id(record["representation_step"])
    )
    if not body.is_volume or abs(body.volume - p.area * record["h"]) > 1e-5:
        raise ValueError("Need a closed prismatic cut " + guid)

    def section(mesh):
        return affinity.rotate(ifc_section.section(mesh, cut), rotation, origin=(0, 0))

    if p.symmetric_difference(section(body)).area > 1e-5:
        raise ValueError("Incomplete opening profile " + guid)
    full = section(ifc_section.geometry(gross, host))
    actual = section(ifc_section.geometry(net, host))
    if (
        p.difference(full).area > 1e-5
        or actual.intersection(box.buffer(-0.00001)).area > 1e-8
    ):
        raise ValueError("Unconfirmed subtraction " + guid)


def pair(data, section, entries, shape, check):
    box, width, depth, gap = shape
    cells = match_cells(section, entries, box, width)
    row = dict(
        cells=[c["id"] for c in cells],
        hosts=[v["host"] for _, v, _ in entries],
        openings=[g for g, _, _ in entries],
        cut_m=section["cut_m"],
        wkt=box.wkt,
        width_m=round(width, 6),
        depth_m=round(depth, 6),
        cavity_m=round(gap, 6),
        status="review",
        transfer_credit=False,
        construction_approved=False,
    )
    try:
        lo = max(v["z"] for _, v, _ in entries)
        hi = min(v["z"] + v["h"] for _, v, _ in entries)
        if not lo + TOL < section["cut_m"] < hi - TOL:
            raise ValueError("No common height at the survey cut")
        for cell, (_, v, _) in zip(cells, entries, strict=True):
            info = cell["vertical"]
            if (
                info["status"] not in ("bounded", "limited")
                or abs(info["floor"]["z_m"] - v["z"]) > TOL
                or v["z"] + v["h"] > info["soffit"]["z_m"] + TOL
            ):
                raise ValueError("Confirm the floor and soffit at " + cell["id"])
        clear(data, section, box, lo, hi, entries)
        for e in entries:
            check(e, section["cut_m"], box)
        row.update(
            status="aligned", z_m=lo, common_height_m=round(hi - lo, 6), reason=NOTE
        )
    except (RuntimeError, ValueError, sh.errors.GEOSException) as exc:
        row.update(reason=str(exc))
    return row


def inspect(data, check):
    cuts = {}
    for floor, section in data["enclosure_review"].items():
        entries = [
            (g, v, sh.from_wkt(v["wkt"]))
            for g, v in sorted(data.get("void_review", {}).items())
            if v["status"] == "exclude"
            and v["representation"] == "Body"
            and v["floor"] == floor
            and v["z"] < section["cut_m"] < v["z"] + v["h"]
        ]
        if len(entries) < 2:
            continue
        tree = sh.STRtree([t[2] for t in entries])
        options = []
        for i, first in enumerate(entries):
            p = first[2]
            for j in sorted(
                tree.query(p, predicate="dwithin", distance=math.sqrt(p.area) + TOL)
            ):
                second = entries[j]
                if j <= i or first[1]["host"] == second[1]["host"]:
                    continue
                shape = opposed(p, second[2])
                if shape is None:
                    continue
                try:
                    result = pair(data, section, (first, second), shape, check)
                except (ValueError, sh.errors.GEOSException):
                    continue
                result["floor"] = floor
                options.append(result)
        counts = Counter(k for r in options for k in r["openings"])
        for item in options:
            if any(counts[k] != 1 for k in item["openings"]):
                item.update(status="review", reason="Ambiguous opposing opening")
        if options:
            cuts[floor] = options
    return cuts


def review(model, settings, data):
    import ifcopenshell.geom

    net = ifcopenshell.geom.settings()
    net.set("use-world-coords", True)
    net.set("disable-opening-subtractions", False)

    def check(e, z, box):
        verify_mesh(model, settings, net, data["rotation_to_north_deg"], e, z, box)

    return inspect(data, check)


def jointly_reserved(data, ids):
    """Only coordinate both sides together. The two room balances remain independent."""
    links = {}
    for floor, options in data.get("paired_openings", {}).items():
        for row in options:
            if row["status"] != "aligned" or not ids.issuperset(row["cells"]):
                continue
            for cell, guid in zip(row["cells"], row["openings"], strict=True):
                links.setdefault(cell, {})[guid] = row
    return links
