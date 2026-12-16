"""Room perimeter evidence from the original wall section and IFC properties.

Unbounded at the horizontal cut is a geometric observation. A ventilated or
unmodelled cavity can also connect to the unbounded part. Keep contrary
property evidence and uncertain openings separate from the measured lengths.
"""

from collections import Counter
import math
import shapely as sh
from shapely import affinity

from . import wall_cells as wc, ifc_section
from .ifc_faces import GRID


def perimeter(area, others, walls, outside, rows, exterior, constant, base, top):
    faces = []
    for guid, wall in walls.items():
        touching = wc.contact(wall, area.boundary)
        if touching.length <= GRID:
            continue
        row = rows[guid]
        if (
            guid not in constant
            or row["z"] > base + GRID
            or row["z"] + row["h"] < top - GRID
        ):
            raise ValueError("Require full-height prismatic wall " + guid)
        adjacent = [p for p in others if wc.contact(wall, p.boundary).length > GRID]
        error = None
        try:
            opposite = wc.opposite(wall, touching, outside, adjacent)
        except ValueError as exc:
            opposite = "UNKNOWN"
            error = str(exc)
        declared = exterior.get(guid)
        if type(declared) is not bool:
            declared = None
        if opposite == "EXTERNAL" and declared is not False:
            kind = "exposed"
        elif opposite == "INTERNAL" and declared is not True:
            kind = "partition"
        else:
            kind = "unresolved"
        faces.append(
            dict(
                wall=guid,
                mark=row["id"],
                contact_m=touching.length,
                opposite=opposite,
                declared_external=declared,
                role=kind,
                **(dict(reason=error) if error else {}),
            )
        )
    if (
        abs(sum(v["contact_m"] for v in faces) - area.length) > GRID * 4
        or abs(
            sh.union_all(
                [wc.contact(walls[r["wall"]], area.boundary) for r in faces],
                grid_size=GRID,
            ).length
            - area.length
        )
        > GRID * 4
    ):
        raise ValueError("Incomplete or duplicated perimeter evidence")
    return sorted(faces, key=lambda v: v["wall"])


def opening_area(op, geometry, wall, area, row, base, top):
    if (
        row["section"] != "void"
        or row["geometry_guid"] != op["void"]
        or row["z"] < base - GRID
        or row["z"] + row["h"] > top + GRID
    ):
        raise ValueError("Check filled opening height or identity " + op["guid"])
    box = geometry.minimum_rotated_rectangle
    width = max(math.dist(a, b) for a, b in wc.lines(box.boundary))
    face = wc.contact(wall, area.boundary)
    if (
        geometry.symmetric_difference(box).area > GRID**2
        or abs(wc.contact(geometry, face).length - width) > 4 * GRID
    ):
        raise ValueError("Check opening contact " + op["guid"])
    return dict(
        guid=op["guid"],
        kind=op["kind"],
        void=op["void"],
        mark=row["id"],
        wall=op["host"],
        width_m=width,
        height_m=row["h"],
        sill_m=row["z"] - base,
        area_m2=width * row["h"],
        unbounded="unbounded" in op["adjacent"],
    )


def check_shape(model, settings, guid, geometry, row):
    mesh = ifc_section.geometry(settings, model.by_guid(guid))
    if not mesh.is_volume or len(mesh.vertices) != 8:
        return False
    for z in [row["z"], row["z"] + row["h"]]:
        points = [v[:2] for v in mesh.vertices if abs(v[2] - z) < GRID]
        if (
            len(points) != 4
            or not sh.MultiPoint(points).convex_hull.hausdorff_distance(geometry)
            < 2 * GRID
        ):
            return False
    return math.isclose(
        mesh.volume, geometry.area * row["h"], rel_tol=1e-5, abs_tol=1e-8
    )


def annotate(model, settings, sections, source, external, constant):
    """Preserve disputed and unassigned faces without promoting the cell to IfcSpace."""
    rows = {r["guid"]: r for r in source}
    for section in sections.values():
        if not section["cells"]:
            continue

        def polygon(record):
            return sh.set_precision(
                affinity.rotate(
                    sh.from_wkt(record["wkt"]),
                    -section["output_rotation_deg"],
                    origin=(0, 0),
                ),
                GRID,
            )

        cells = {c["id"]: polygon(c) for c in section["cells"]}
        walls = {w["guid"]: polygon(w) for w in section["walls"]}
        apertures = {r["guid"]: polygon(r) for r in section["openings"]}
        outside, _ = wc.partition(
            [dict(p=p) for p in [*walls.values(), *apertures.values()]]
        )
        unresolved = sorted(set(r["guid"] for r in section["pending"]))
        section["unassigned_openings"] = sorted(
            set(r["guid"] for r in section["openings"] if not r["adjacent"])
            | {
                g
                for g in unresolved
                if rows.get(g, {}).get("kind") in ("DOOR", "WINDOW")
            }
        )
        for c in section["cells"]:
            try:
                v = c["vertical"]
                if not (
                    v.get("floor")
                    and v.get("soffit")
                    and v["floor"]["complete"]
                    and (v["status"] in ("bounded", "limited") or "soffit_edge" in v)
                ):
                    raise ValueError("No supported floor or soffit for exposure check")
                base, top = v["floor"]["z_m"], v["soffit"]["z_m"]
                ref = c["id"]
                area = cells[ref]
                faces = perimeter(
                    area,
                    [p for name, p in cells.items() if name != ref],
                    walls,
                    outside,
                    rows,
                    external,
                    constant,
                    base,
                    top,
                )
                if {f["wall"] for f in faces} != set(c["walls"]):
                    raise ValueError("Different wall contacts")
                openings = []
                for op in section["openings"]:
                    if ref not in op["adjacent"]:
                        continue
                    guid = op["guid"]
                    p = apertures[guid]
                    if op["host"] not in c["walls"] or not check_shape(
                        model, settings, op["void"], p, rows[guid]
                    ):
                        raise ValueError("Check prismatic opening " + guid)
                    openings.append(
                        opening_area(
                            op, p, walls[op["host"]], area, rows[guid], base, top
                        )
                    )
                if Counter(r["guid"] for r in openings) != Counter(
                    c["doors"] + c["windows"]
                ):
                    raise ValueError("Incomplete room opening inventory")
                c["exposure"] = dict(
                    status="review",
                    perimeter_m=area.length,
                    faces=faces,
                    openings=openings,
                    unresolved_walls=[
                        f["wall"] for f in faces if f["role"] == "unresolved"
                    ],
                    section_holds=unresolved,
                )
            except (ValueError, RuntimeError, sh.errors.GEOSException) as exc:
                c["exposure"] = dict(status="review", reason=str(exc))
