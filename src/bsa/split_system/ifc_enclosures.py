"""Review-only plan enclosures from same-plane wall cuts and hosted IFC fills."""

import math
from collections import Counter, defaultdict

import shapely as sh
from shapely import affinity
from bsa.field import spaces
from . import ifc_section, wall_cells

GRID = wall_cells.GRID
NOTE = (
    "Single horizontal cut through walls and explicitly filled voids. "
    "Door contacts show geometric adjacency only. Check use, access, height, "
    "unfilled openings and vertical changes before adopting any enclosure."
)


def section_at(model, settings, row, z):
    item = model.by_guid(row["guid"])
    host = None
    if row["kind"] == "WALL":
        obj = item
    else:
        obj = ifc_section.filled_opening(item)
        if not obj or obj.GlobalId != row["geometry_guid"] or len(obj.HasFillings) != 1:
            raise ValueError("No unique filled opening")
        links = obj.VoidsElements
        if len(links) != 1 or not links[0].RelatingBuildingElement.is_a("IfcWall"):
            raise ValueError("Missing unique wall host")
        host = links[0].RelatingBuildingElement.GlobalId
    raw = ifc_section.section(ifc_section.geometry(settings, obj), z)
    p = sh.set_precision(raw, GRID)
    if p.is_empty or not p.is_valid:
        raise ValueError("Unavailable horizontal section")
    return dict(row, p=p, host=host)


def frontages(void):
    """Locate the two jambs and the two sides at mid-span of a compact opening."""
    if not isinstance(void, sh.Polygon) or void.interiors:
        raise ValueError("Non-simple opening")
    span, depth, ux, uy = spaces.frame(void)
    if span <= depth + 2 * GRID:
        raise ValueError("Unresolved opening axis")
    centre = void.minimum_rotated_rectangle.centroid

    def chord(dx, dy):
        line = sh.LineString(
            [(centre.x + i * dx, centre.y + i * dy) for i in (-span, span)]
        )
        part = wall_cells.contact(void, line)
        if not isinstance(part, sh.LineString) or part.is_empty or part.length < GRID:
            raise ValueError("Split opening section")
        return tuple(sh.Point(part.coords[i]) for i in (0, -1))

    return chord(ux, uy), chord(-uy, ux)


def adjacency(record, faces, tree):
    cells = []
    for point in record["ends"]:
        matches = [
            int(i)
            for i in tree.query(point, predicate="dwithin", distance=2 * GRID)
            if faces[i].boundary.distance(point) <= 2 * GRID
        ]
        if len(matches) != 1:
            return None
        cells.append(matches[0])
    if cells[0] == cells[1]:
        return None
    return sorted(cells)


def enclosures(sections, prior, *, level, cut):
    """Use the surveyed opening itself. Never dilate a wall to close an unknown gap."""
    walls = {r["guid"]: r for r in sections if r["kind"] == "WALL"}
    inserts = [r for r in sections if r["kind"] in ("DOOR", "WINDOW")]
    duplicates = Counter(r["geometry_guid"] for r in inserts)
    pending = list(prior)
    accepted = []
    for item in sorted(inserts, key=lambda r: r["guid"]):
        try:
            host = walls.get(item["host"])
            if (
                host is None
                or host["floor"] != item["floor"]
                or item["section"] != "void"
                or duplicates[item["geometry_guid"]] != 1
            ):
                raise ValueError("Inconsistent host, level or opening identity")
            jambs, ends = frontages(item["p"])
            if any(p.distance(host["p"]) > 2 * GRID for p in jambs):
                raise ValueError("Opening jambs do not meet their wall")
            accepted.append(dict(item, ends=ends))
        except ValueError as exc:
            pending.append(dict(guid=item["guid"], reason=str(exc)))
    outside, cells = wall_cells.partition([*walls.values(), *accepted])
    rows = wall_cells.candidates(cells, list(walls.values())) if cells else []
    identifiers = ["unbounded"] + [f"{level}-C{n + 1:03d}" for n in range(len(rows))]
    for label, row in zip(identifiers[1:], rows, strict=True):
        row.update(id=label, doors=[], windows=[])
    openings = []
    if outside is not None:
        faces = [outside, *cells]
        tree = sh.STRtree(faces)
        for insert in accepted:
            linked = adjacency(insert, faces, tree)
            guid = insert["guid"]
            if not linked:
                pending.append(dict(guid=guid, reason="Ambiguous centreline incidence"))
            else:
                for idx in linked:
                    if idx:
                        rows[idx - 1][
                            "doors" if insert["kind"] == "DOOR" else "windows"
                        ].append(guid)
            openings.append(
                dict(
                    guid=guid,
                    kind=insert["kind"],
                    host=insert["host"],
                    void=insert["geometry_guid"],
                    adjacent=[identifiers[i] for i in linked] if linked else [],
                    wkt=insert["p"].wkt,
                )
            )
    return dict(
        cut_m=cut,
        method=NOTE,
        status="review",
        cells=rows,
        walls=[dict(guid=k, wkt=v["p"].wkt) for k, v in sorted(walls.items())],
        openings=openings,
        pending=pending,
        door_linked=sum(bool(v["doors"]) for v in rows),
        construction_approved=False,
    )


def orient(sections, rotation):
    """Rotate the completed survey once, after all face and wall intersections."""
    if type(rotation) not in (int, float) or not math.isfinite(rotation):
        raise ValueError("An explicit finite survey rotation is required")
    for floor, section in sections.items():
        section.update(
            section_frame="IFC world metres before rotation",
            output_rotation_deg=rotation,
        )
        if rotation == 0:
            # Preserve the native identifiers, incidence and exact WKT for an aligned cut.
            continue
        # Northing sort order can change when a cut is solved in the IFC frame.
        # Give the revised frame a distinct namespace to reject stale selections.
        names = {"unbounded": "unbounded"}
        for cell in section["cells"]:
            previous = cell["id"]
            cell["id"] = f"{floor}-P{len(names):03d}"
            names[previous] = cell["id"]
        for opening in section["openings"]:
            opening["adjacent"] = [names[key] for key in opening["adjacent"]]
        for row in (*section["cells"], *section["walls"], *section["openings"]):
            source = sh.from_wkt(row["wkt"])
            survey = affinity.rotate(source, rotation, origin=(0, 0))
            if survey.is_empty or not survey.is_valid:
                raise ValueError("Invalid survey orientation on " + floor)
            # Avoid a second precision reduction through geometry.wkt.
            row["wkt"] = sh.to_wkt(survey, rounding_precision=-1)


def diagnostic(model, settings, elements, findings):
    """Retain the original wall-only survey for comparison. Resolve no space by guess."""
    groups = defaultdict(list)
    for item in elements:
        groups[item["floor"]].append(item)
    results = {}
    for floor, record in findings.items():
        cut = record.get("reference_z_m")
        entries = groups[floor]
        if cut is None or any(r["category"] == "area" for r in entries):
            continue
        sections = []
        problems = []
        for row in entries:
            if (
                row["kind"] not in ("WALL", "DOOR", "WINDOW")
                or not row["z"] < cut < row["z"] + row["h"]
            ):
                continue
            if row["kind"] != "WALL" and row["section"] != "void":
                problems.append(
                    dict(guid=row["guid"], reason="Unhosted body envelope excluded")
                )
                continue
            try:
                sections.append(section_at(model, settings, row, cut))
            except (RuntimeError, ValueError) as exc:
                problems.append(dict(guid=row["guid"], reason=str(exc)))
        if any(section["kind"] == "WALL" for section in sections):
            results[floor] = enclosures(sections, problems, level=floor, cut=cut)
    return results


def survey(model, settings, elements, findings, levels, rotation):
    """Solve all incidence and height checks before changing coordinate frames."""
    from . import ifc_vertical

    sections = diagnostic(model, settings, elements, findings)
    if not sections:
        return {}, {}
    vertical = ifc_vertical.review(model, sections, levels, 0)
    orient(sections, rotation)
    return sections, vertical
