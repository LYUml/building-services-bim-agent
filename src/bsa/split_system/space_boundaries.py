"""Check measured room contacts, shading, opening holds and virtual boundary assumptions."""

import math

import shapely as sh

# Only snap calculation coordinates to a micron. Do not shrink window or wall checks.
GRID = 1e-6


def selected_holds(data, selected):
    return sorted(data.get("area_review", {}).keys() & set(selected))


def affected(data, scope):
    return {
        key: data["rooms"][key]["unfilled_voids"]
        for key in sorted(set(scope) & data["rooms"].keys())
        if data["rooms"][key].get("unfilled_voids")
    }


def check_rooms(data, scope):
    if not data.get("void_review"):
        return
    holds = affected(data, scope)
    if holds:
        guid, voids = next(iter(holds.items()))
        raise ValueError("Confirm unfilled wall void " + voids[0] + " at room " + guid)


def conflicts(data, selected):
    """Retain the hold on the same floor and across all overlapping height bands."""
    if not data.get("shading_assemblies"):
        return []
    rooms = [data["rooms"][guid] for guid in selected]
    return [
        key
        for key, item in data["shading_assemblies"].items()
        if not rooms
        or any(
            room["floor"] == item["floor"]
            or any(
                min(room["z"] + room["height_m"], part["high_m"])
                >= max(room["z"], part["low_m"]) - GRID
                for part in item["parts"].values()
            )
            for room in rooms
        )
    ]


def adopt(data, scope, cfg):
    """A heat balance convention needs an explicit source for each virtual contact."""
    if conflicts(data, scope):
        raise ValueError("Review shading device geometry on the affected storey")
    selected = {}
    for guid in scope:
        review = data["rooms"][guid].get("connection_review", {})
        if review.get("status") == "covered":
            selected[guid] = dict(review)
    virtual = {g for g, r in selected.items() if r["virtual_internal_m"]}
    policy = cfg.get("adiabatic_virtual", {})
    if not isinstance(policy, dict) or set(policy) != virtual:
        raise ValueError(
            "Confirm adiabatic_virtual basis for each affected space "
            + ", ".join(sorted(virtual))
        )
    for guid, note in policy.items():
        if (
            not isinstance(note, str)
            or not note.strip()
            or not note.isprintable()
            or len(note) > 240
        ):
            raise ValueError(
                "Specify the project basis for the virtual boundary assumption"
            )
        selected[guid]["adiabatic_assumption"] = note
    return selected


def partitions(room, index, links):
    if not links:
        raise ValueError("Missing IFC wall boundaries for " + room["id"])
    by_wall = {}
    for ref in links:
        key = ref["wall"]
        kind = ref["boundary"]
        inferred = (
            ref["kind"] == "INFERRED" and ref.get("source") == "closed_wall_sections"
            and ref.get("relationship") is None and ref.get("contact_m", 0)>GRID
        )
        if (ref["kind"] != "PHYSICAL" and not inferred) or kind not in ("INTERNAL", "EXTERNAL"):
            raise ValueError("Unresolved physical wall boundary for " + room["id"])
        if by_wall.setdefault(key, kind) != kind:
            raise ValueError("Conflicting wall exposure for " + room["id"])
    result = []
    for key, kind in by_wall.items():
        wall = index.get(key)
        if (
            not wall
            or wall["kind"] != "WALL"
            or wall["z"] > room["z"] + GRID
            or wall["z"] + wall["h"] < room["z"] + room["h"] - GRID
        ):
            raise ValueError("Check full-height IFC boundary wall " + key)
        result.append((wall["p"], kind == "EXTERNAL", key))
    return result


def edges(a, b, parts):
    """Split at wall transitions. Each interval must have exactly one exposure."""
    edge = sh.LineString([a, b])
    runs = []
    for face, external, wall in parts:
        shared = sh.intersection(edge, face, grid_size=GRID)
        for part in sh.get_parts(shared):
            if part.length <= GRID:
                continue
            first, last = [
                edge.project(sh.Point(p)) for p in (part.coords[0], part.coords[-1])
            ]
            left, right = sorted((first, last))
            runs.append((left, right, external, wall))
    result = []
    end = 0
    for left, right, external, wall in sorted(runs):
        if abs(left - end) > 2 * GRID:
            raise ValueError("Gap or overlap along boundary wall " + wall)
        if result and result[-1]["out"] == external:
            result[-1]["b"] = list(edge.interpolate(right).coords[0])
        else:
            result.append(
                dict(
                    a=list(a if not result else result[-1]["b"]),
                    b=list(edge.interpolate(right).coords[0]),
                    out=external,
                    glass=0.0,
                )
            )
        end = right
    if not result or abs(end - edge.length) > 2 * GRID:
        raise ValueError("Incomplete physical IFC wall coverage")
    result[-1]["b"] = list(b)
    return result


def verify(room, walls, links, strips):
    """Respect physical wall contacts and require complete, non-overlapping perimeter evidence."""
    checked = partitions(room, walls, links)
    declared = {k: outside for _, outside, k in checked}
    identities = {r["relationship"]: r["wall"] for r in links}
    if not strips or room["p"].geom_type != "Polygon" or room["p"].interiors:
        raise ValueError("Need a single perimeter and all declared surfaces")
    actual = sorted(row["relationship"] for row in strips if row["kind"] == "PHYSICAL")
    if actual != sorted(link["relationship"] for link in links):
        raise ValueError("Connection set differs from declared physical links")
    if len({r["relationship"] for r in strips}) != len(strips):
        raise ValueError("Duplicate connection identity")
    boundary = room["p"].boundary
    available = {
        key: wall["p"]
        for key, wall in walls.items()
        if wall["kind"] == "WALL"
        and wall["z"] <= room["z"] + GRID
        and wall["z"] + wall["h"] >= room["z"] + room["h"] - GRID
        and wall["p"].intersects(boundary)
    }
    covered = sh.union_all(list(available.values()), grid_size=GRID)
    parts = []
    returns = set()
    virtual_m = 0
    for strip in strips:
        key, owner = strip["relationship"], strip["wall"]
        line = sh.from_wkt(strip["wkt"])
        external = strip["boundary"] == "EXTERNAL"
        if (
            not math.isfinite(strip["low_m"])
            or not math.isfinite(strip["high_m"])
            or strip["low_m"] > room["z"] + GRID
            or strip["high_m"] < room["z"] + room["h"] - GRID
            or line.geom_type != "LineString"
            or not line.is_simple
            or line.length <= GRID
            or sh.difference(line, boundary, grid_size=GRID).length > 2 * GRID
        ):
            raise ValueError("Check the extent of the supplied connection " + key)
        if (
            strip["kind"] == "VIRTUAL"
            and strip["boundary"] == "INTERNAL"
            and owner is None
        ):
            if any(
                tag in declared
                and declared[tag]
                and sh.intersection(line, wall, grid_size=GRID).length > GRID
                for tag, wall in available.items()
            ):
                raise ValueError("Virtual segment overlaps an external wall " + key)
            virtual_m += line.length
        else:
            if (
                strip["kind"] != "PHYSICAL"
                or strip["boundary"] not in ("EXTERNAL", "INTERNAL")
                or identities.get(key) != owner
                or owner not in declared
                or declared[owner] != external
            ):
                raise ValueError("Connection does not match its wall")
            if sh.difference(line, covered, grid_size=GRID).length > 2 * GRID:
                raise ValueError("Unbacked physical connection " + key)
            if (
                owner not in available
                or sh.intersection(line, available[owner], grid_size=GRID).length
                <= GRID
            ):
                raise ValueError("Missing contact with the declared wall " + key)
            for tag, wall in available.items():
                if sh.intersection(line, wall, grid_size=GRID).length <= GRID:
                    continue
                if tag in declared and declared[tag] != external:
                    raise ValueError("Contradictory exposure " + key)
                elif tag not in declared:
                    returns.add(tag)
        parts.append((line, external, key))
    coords = list(room["p"].exterior.coords)
    for a, b in zip(coords, coords[1:]):
        edges(a, b, parts)
    return parts, dict(
        full_height=True,
        virtual_internal_m=virtual_m,
        wall_returns=sorted(returns),
        segments=strips,
        scope="Exposure in the space frame. A virtual segment supplies no wall, door, air transfer or separation.",
    )


def physical(room, walls, source):
    """Check physical links once, including any explicit connection surfaces."""
    if "wall_boundaries" not in source:
        if "connection_review" in source:
            raise ValueError("Missing wall records for connection review at " + room["id"])
        return None
    links = source["wall_boundaries"]
    if "connection_review" not in source:
        return partitions(room, walls, links)
    review = source["connection_review"]
    parts, live = verify(room, walls, links, review["segments"])
    if (
        any(review.get(k) != v for k, v in live.items())
        or live["virtual_internal_m"] and not review.get("adiabatic_assumption")
    ):
        raise ValueError("Check IFC connection evidence for " + room["id"])
    return parts
