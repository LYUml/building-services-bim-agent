"""Room-specific overhead exclusion measured from a declared horizontal soffit."""

import math
from copy import deepcopy

import shapely as sh

from . import design_fields
from .interference import SectionConflict


def surveyed(plan):
    return {
        key: r["ceiling_reserve"]
        for key, r in plan.get("room_cells", {}).items()
        if "ceiling_reserve" in r
    }


def apply(plan, source, rooms, bodies):
    limits = surveyed(plan)
    spec = source.get("ceiling_reserves", {})
    if (
        not isinstance(spec, dict)
        or ("ceiling_reserves" in source and not spec)
        or spec.keys() - rooms.keys()
    ):
        raise ValueError("Expected ceiling reserves by selected room key")
    if not limits and not spec:
        return
    if limits:
        plan["source_pending"].append(
            dict(
                reason="Check ceiling thickness, supports and service access. The overhead reserve is a coordination restriction.",
                rooms=sorted(limits),
            )
        )
    policy = source["clearance"]
    gap = policy["clearance_m"]
    records = {}
    for key, instruction in sorted((limits | spec).items()):
        design_fields.fields(instruction, "soffit_m depth_m basis source")
        soffit = instruction["soffit_m"]
        depth = instruction["depth_m"]
        if (
            instruction["basis"] not in ("brief", "survey", "assumption")
            or not isinstance(instruction["source"], str)
            or not instruction["source"].strip()
            or any(
                type(x) not in (int, float) or not math.isfinite(x)
                for x in [soffit, depth]
            )
            or depth < 0.003
        ):
            raise ValueError(
                "Document the soffit and reserved depth in metres for " + key
            )
        room = rooms[key]
        base = soffit - depth
        if key in limits:
            limit = limits[key]
            if (
                abs(soffit - limit["soffit_m"]) > 1e-6
                or base > limit["soffit_m"] - limit["depth_m"] + 1e-6
            ):
                raise ValueError("Cannot relax surveyed ceiling limit at " + key)
        floor = room["z"]
        if base < floor + policy["free_m"] or soffit > floor + room["h"] + 1e-6:
            raise ValueError("Ceiling reserve outside usable room height " + key)
        # Include crossing mains and the clearance envelope at the room edge.
        margin = {}
        for tag, shape, low, top in bodies:
            if (
                low >= floor + room["h"]
                or top <= floor
                or room["p"].distance(shape) >= gap
            ):
                continue
            margin[tag] = base - top
            if margin[tag] < gap - 1e-7:
                raise SectionConflict("Ceiling reserve " + key + " / " + tag, tag)
        if not margin:
            raise ValueError("No services to coordinate in " + key)
        critical = min(margin, key=lambda k: (margin[k], k))
        records[key] = dict(
            instruction,
            underside_m=base,
            floor_m=floor,
            minimum_clearance_m=gap,
            limiting_mark=critical,
            clearance_m=margin[critical],
            checked=sorted(margin),
        )
    plan["ceiling_reserves"] = records


def embed(plan):
    for i, level in enumerate(plan["levels"], 1):
        for room in level["boundaries"]:
            key = room["key"]
            row = plan.get("ceiling_reserves", {}).get(key)
            if row:
                # Never turn a note, file name or IFC description into a Revit name.
                name = "CZ-" + key
                level["objects"][name] = [
                    dict(
                        z=row["underside_m"],
                        h=row["depth_m"],
                        rings=[deepcopy(room["ring"])],
                    )
                ]
                row.update(mark=f"AT Floor {i} {name}", level=i)


def family_top(design, item, mark):
    """Check the recessed casing and collars in the device's own axes."""
    body = item.get("service_body", {})
    points = body.get("vertices_m", [])
    if body.get("unavailable") or not body.get("solids") or len(points) < 8:
        raise ValueError("Missing native family solid at " + mark)
    origin = design["xyz"]
    theta = design.get("angle", 0)
    c, s = math.cos(theta), math.sin(theta)
    axes = [[], [], []]
    for point in points:
        if len(point) != 3 or not all(math.isfinite(k) for k in point):
            raise ValueError("Invalid native family vertex at " + mark)
        x, y, z = [a - b for a, b in zip(point, origin, strict=True)]
        for edge, offset in zip(axes, (c * x + s * y, c * y - s * x, z), strict=True):
            edge.append(offset)
    # The generic recirculation family reserves 12 mm per face around
    # its central extrusion for collars. No part may exceed the specified box.
    for axis, extent in zip(axes, design["size"], strict=True):
        half = extent / 2
        if any(
            not half - 0.012 - 1e-5 <= v <= half + 1e-5 for v in (max(axis), -min(axis))
        ):
            raise ValueError(
                "Reopened family differs from the design envelope at " + mark
            )
    return max(p[2] for p in points)


def model_clearance(plan, items, record, base):
    """Read solid elevations independently of the nominal clearance check."""
    tops = {}
    for mark in record["checked"]:
        item = items[mark]
        if mark in plan["nodes"]:
            tops[mark] = family_top(plan["nodes"][mark], item, mark)
        else:
            a, b = item["axis_m"]
            radius = 0 if math.dist(a[:2], b[:2]) < 1e-6 else item["diameter_mm"] / 2000
            tops[mark] = max(a[2], b[2]) + radius
    top = max(tops.values())
    gap = base - top
    if not gap >= max(record["minimum_clearance_m"], record["clearance_m"]) - 1e-5:
        raise ValueError("Insufficient reopened service clearance")
    return dict(
        top_m=top,
        gap_m=gap,
        top_by_mark_m=tops,
        governing=sorted(k for k, z in tops.items() if abs(z - top) < 1e-6),
    )


def verify(plan, observed, *, items=None):
    """Verify both horizontal faces of each solid in shared survey coordinates."""
    targets = plan.get("ceiling_reserves", {})
    marks = {r["mark"] for r in targets.values()}
    found = {r["mark"]: r for r in observed}
    if (
        len(found) != len(observed)
        or found.keys() != marks
        or len(marks) != len(targets)
    ):
        raise ValueError("Unexpected or missing ceiling reserve")
    checked = {}
    for key, design in targets.items():
        mark = design["mark"]
        record = found[mark]
        level = plan["levels"][design["level"] - 1]
        ring = level["objects"]["CZ-" + key][0]["rings"][0]
        polygon = sh.Polygon(ring)
        volume = polygon.area * design["depth_m"]
        if (
            record.get("name") != mark
            or record.get("unavailable")
            or not math.isclose(
                record.get("volume_m3", 0), volume, rel_tol=1e-6, abs_tol=1e-7
            )
        ):
            raise ValueError("Check reopened ceiling solid " + mark)
        for side, attr in (("lower", "underside_m"), ("upper", "soffit_m")):
            pts = record.get(side) or []
            if len(pts) < 3 or any(not abs(p[2] - design[attr]) <= 1e-5 for p in pts):
                raise ValueError("Check reopened ceiling elevation " + mark)
            shape = sh.Polygon([p[:2] for p in pts])
            if (
                not shape.is_valid
                or not shape.boundary.hausdorff_distance(polygon.boundary) <= 1e-5
            ):
                raise ValueError("Check reopened ceiling outline " + mark)
        checked[key] = dict(
            mark=mark,
            id=record["id"],
            soffit_m=record["upper"][0][2],
            underside_m=record["lower"][0][2],
            volume_m3=record["volume_m3"],
        )
        if items is not None:
            checked[key]["model"] = model_clearance(
                plan, items, design, checked[key]["underside_m"]
            )
    return checked
