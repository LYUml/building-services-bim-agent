"""Read-only thermal cross-check from IFC solids, Revit rooms and printed fields.

This independent path checks convex prismatic walls and rectangular filled
openings. Never convert an unmatched section or proposed outdoor duty to a pass.
"""

import math

import ifcopenshell
import ifcopenshell.geom as geom
import ifcopenshell.util.element as element
import ifcopenshell.util.shape as shape
import shapely as sh
from shapely.affinity import translate

from check_soffit_edge import local
from check_ceiling_surfaces import faces
from parity import require


def close(value, target):
    return math.isclose(value, target, rel_tol=1e-8, abs_tol=1e-5)


def geometry(obj, settings):
    item = geom.create_shape(settings, obj)
    vertices = shape.get_vertices(item.geometry)
    low = float(min(vertices[:, 2]))
    high = float(max(vertices[:, 2]))
    outlines = [
        sh.set_precision(
            sh.MultiPoint(
                [p[:2] for p in vertices if abs(p[2] - z) < 1e-6]
            ).convex_hull,
            1e-6,
        )
        for z in (low, high)
    ]
    valid = (
        high > low
        and outlines[0].area > 0
        and outlines[0].equals(outlines[1])
        and abs(shape.get_volume(item.geometry) - outlines[0].area * (high - low))
        < 1e-5
    )
    return outlines[0], low, high, valid


def opposite(wall, segment, outside, cells):
    # Translate the actual contact to the far supporting line of the wall,
    # then intersect it with the free regions on that side.
    segment = sh.line_merge(segment)
    require(
        isinstance(segment, sh.LineString) and segment.length > 1e-6,
        "Expected one wall edge",
    )
    (x, y), (u, v) = segment.coords[0], segment.coords[-1]
    require(close(segment.length, math.hypot(u - x, v - y)), "Bent room edge")
    nx, ny = (y - v) / segment.length, (u - x) / segment.length
    shift = max(((a - x) * nx + (b - y) * ny for a, b in wall.exterior.coords), key=abs)
    back = sh.set_precision(
        translate(segment, nx * shift, ny * shift), 1e-6
    ).intersection(wall.boundary)
    out = back.intersection(outside.boundary).length
    inside = sum(back.intersection(p.boundary).length for p in cells)
    if inside > 1e-6 and out <= 1e-6:
        return "INTERNAL"
    if inside <= 1e-6 and abs(out - segment.length) < 4e-6:
        return "EXTERNAL"
    return "UNKNOWN"


class Shell:
    def __init__(self, path):
        model = ifcopenshell.open(str(path))
        (self.north,) = {
            round(math.degrees(math.atan2(*c.TrueNorth.DirectionRatios[:2])), 9)
            for c in model.by_type(
                "IfcGeometricRepresentationContext", include_subtypes=False
            )
            if c.TrueNorth
        }
        _, self.floors, self.soffits = faces(model)
        settings = geom.settings()
        settings.set(settings.USE_WORLD_COORDS, True)
        settings.set(settings.DISABLE_OPENING_SUBTRACTIONS, True)
        self.walls = {}
        self.openings = {}
        for w in model.by_type("IfcWall"):
            if not w.Representation:
                continue
            self.walls[w.GlobalId] = (w, geometry(w, settings))
            for relationship in w.HasOpenings:
                void = relationship.RelatedOpeningElement
                for filling in void.HasFillings:
                    obj = filling.RelatedBuildingElement
                    if obj.is_a("IfcWindow") or obj.is_a("IfcDoor"):
                        require(obj.GlobalId not in self.openings, "Duplicate fill")
                        self.openings[obj.GlobalId] = (
                            obj,
                            w.GlobalId,
                            void.GlobalId,
                            geometry(void, settings),
                        )

    def check(self, room, polygon, record, cut, printed):
        p = local(polygon, self.north)
        base = room["level_m"]
        floor = sh.union_all(
            [
                part
                for z, parts in self.floors.items()
                if close(z, base)
                for part in parts
            ]
        )
        require(floor.buffer(2e-6).covers(p), "No full IFC floor")
        top = min(
            z
            for z, parts in self.soffits.items()
            if z > base + 1e-6 and any(s.intersection(p).area > 1e-7 for s in parts)
        )
        require(base < cut < top, "Wall section outside the room")
        walls = {k: v for k, v in self.walls.items() if v[1][1] < cut < v[1][2]}
        solid = sh.union_all([g[0] for _, g in walls.values()], grid_size=1e-6)
        free = solid.envelope.buffer(2, join_style="mitre").difference(solid)
        cells = list(sh.get_parts(free))
        (outside,) = [q for q in cells if q.bounds[0] < solid.bounds[0]]
        cells.remove(outside)
        require(
            any(q.equals(p) for q in cells), "No closed wall cell for native boundary"
        )
        expected = {
            k: raw
            for k, raw in walls.items()
            if raw[1][0].intersection(p.boundary).length > 1e-6
        }
        observed = {r["wall"]: r for r in record["faces"]}
        require(
            observed.keys() == expected.keys()
            and len(observed) == len(record["faces"])
            and close(record["perimeter_m"], p.length)
            and record["status"] == "review",
            "Incomplete wall inventory",
        )
        disputed = []
        cases = {"declared": {}, "outdoors": {}}
        for guid, (wall, (foot, lo, hi, valid)) in expected.items():
            require(
                valid and lo <= base + 1e-6 and hi >= top - 1e-6,
                "Wall not a full height prism",
            )
            line = foot.intersection(p.boundary)
            kind = opposite(foot, line, outside, cells)
            ext = element.get_pset(wall, "Pset_WallCommon", "IsExternal")
            row = observed[guid]
            mark = "s" + str(wall.id())
            if kind == "INTERNAL" and ext is not True:
                role = "partition"
            elif kind == "EXTERNAL" and ext is not False:
                role = "exposed"
            else:
                role = "unresolved"
                disputed.append(guid)
                printed(
                    [
                        room["number"],
                        mark,
                        guid,
                        f"{line.length:.3f}",
                        {True: "External", False: "Internal", None: "Missing"}[ext],
                        kind,
                        "Both" if ext else "B only",
                    ]
                )
            require(
                row["opposite"] == kind
                and row["role"] == role
                and row["declared_external"] is ext
                and row["mark"] == mark
                and close(row["contact_m"], line.length),
                "IFC wall contact " + mark,
            )
            if role != "partition":
                cases["outdoors"][guid] = line.length
            if role == "exposed" or ext is True:
                cases["declared"][guid] = line.length
        require(
            sorted(disputed) == record["unresolved_walls"]
            and close(sum(r["contact_m"] for r in observed.values()), p.length),
            "Wall disputes or length",
        )
        pending = []
        apertures = {}
        for guid, (obj, host, void, (foot, lo, hi, valid)) in self.openings.items():
            if host not in walls or hi <= base + 1e-6 or lo >= top - 1e-6:
                continue
            if not any(foot.intersection(c.boundary).length > 1e-6 for c in cells):
                pending.append(guid)
                continue
            width = foot.intersection(p.boundary).length
            if width <= 1e-6:
                continue
            require(
                host in expected
                and valid
                and lo >= base - 1e-6
                and hi <= top + 1e-6
                and close(foot.minimum_rotated_rectangle.area, foot.area)
                and close(
                    width,
                    max(
                        math.dist(a, b)
                        for a, b in zip(
                            list(foot.exterior.coords)[:-1],
                            list(foot.exterior.coords)[1:],
                        )
                    ),
                ),
                "IFC fill dimensions",
            )
            apertures[guid] = dict(
                guid=guid,
                wall=host,
                void=void,
                kind="DOOR" if obj.is_a("IfcDoor") else "WINDOW",
                width_m=width,
                height_m=hi - lo,
                area_m2=width * (hi - lo),
                sill_m=lo - base,
                unbounded=bool(foot.intersection(outside.boundary).length > 1e-6),
            )
        require(sorted(pending) == record["unassigned_openings"], "Unassigned openings")
        require(
            len(apertures) == len(record["openings"])
            and apertures.keys() == {r["guid"] for r in record["openings"]},
            "IFC opening inventory",
        )
        for row in record["openings"]:
            for k, v in apertures[row["guid"]].items():
                require(
                    close(row[k], v) if type(v) is float else row[k] == v,
                    "Opening evidence " + k,
                )
        return p.area, top - base, cases, apertures


def verify(shell, spec, key, room, p, record, cut, unit, equipment, printed):
    cfg = spec["thermal"]
    task = spec["loads"][key]
    use = spec["rooms"][key]["use"]
    profile = cfg["uses"][use]
    envelope = record["envelope"]
    area, h, cases, apertures = shell.check(room, p, envelope, cut, printed)
    count = task.get("people", math.ceil(area / profile["m2_person"]))
    rho = spec["limits"]["rho"]
    cp = spec["cp_j_kgk"]
    summer = cfg["hot_c"] - cfg["cool_c"]
    winter = cfg["heat_c"] - cfg["cold_c"]
    moisture = cfg["latent_heat"] * cfg["delta_w"]
    outdoor = count * profile["lps_person"] + area * profile["lps_m2"]
    require(
        record["people"] == count
        and record["thermal_verified"] is False
        and record["ventilation_delivered"] is False,
        "Occupancy or unsupported verification " + key,
    )
    sensible = (
        task["fixed_sensible_w"]
        + count * profile["sensible_w_person"]
        + area * task["sensible_w_m2"]
    )
    infiltration = area * h * cfg["ach"] * rho / 3600
    latent = count * profile["latent_w_person"] + infiltration * moisture
    fixed = (
        area
        * (task["roof_fraction"] * cfg["roof"] + task["base_fraction"] * cfg["base"])
        + infiltration * cp
    )
    rows = {}
    for case, walls in cases.items():
        openings = {
            k: v for k, v in apertures.items() if v["wall"] in walls and v["unbounded"]
        }
        glass = sum(
            r["area_m2"] * cfg[r["kind"].lower() + "_fraction"]
            for r in openings.values()
        )
        run = sum(walls.values())
        ua = fixed + cfg["wall"] * h * run + glass * (cfg["glass"] - cfg["wall"])
        watts = sensible + summer * ua + cfg["solar_glass_w_m2"] * glass
        expected = dict(
            facade_m=run,
            glass_m2=glass,
            sensible_w=watts,
            latent_w=latent,
            cooling_w=watts + latent,
            heating_w=winter * ua,
        )
        rows[case] = expected
        result = record["cases"][case]
        program = result["program"]
        require(
            result["openings"] == sorted(openings)
            and all(close(result[k], v) for k, v in expected.items())
            and program["use"] == use
            and program["people"] == count
            and program["field_verified"] is False
            and program["basis"] == "assumption"
            and close(program["outdoor_lps"], outdoor)
            and close(program["latent_w"], count * profile["latent_w_person"])
            and close(program["sensible_w"], count * profile["sensible_w_person"]),
            "Envelope or design gains " + key + " " + case,
        )
    demand = {}
    required = {}
    for part in ("sensible_w", "latent_w", "cooling_w", "heating_w"):
        demand[part] = max(r[part] for r in rows.values())
        required[part] = demand[part] * (1 + spec["reserve_fraction"])
        require(
            close(record["design"][part], demand[part])
            and close(record["required"][part], required[part])
            and equipment[part] >= required[part] - 1e-5,
            "Equipment limit " + key + " " + part,
        )
    mass = outdoor * rho / 1000
    separate = dict(
        lps=outdoor,
        sensible_w=summer * cp * mass,
        latent_w=mass * moisture,
        heating_w=winter * cp * mass,
    )
    require(
        all(close(record["outdoor"][k], v) for k, v in separate.items()),
        "Separate outdoor duty " + key,
    )
    number = room["number"]
    printed(
        [
            number,
            str(count),
            str(len(envelope["unresolved_walls"])),
            str(len(envelope["unassigned_openings"])),
            *[
                format(r[name], fmt)
                for name, fmt in (
                    ("facade_m", ".3f"),
                    ("glass_m2", ".3f"),
                    ("sensible_w", ".1f"),
                )
                for r in rows.values()
            ],
        ]
    )
    printed(
        [
            number,
            unit,
            *[f"{v:.1f} / {equipment[k]:.1f}" for k, v in required.items()],
            f"{equipment['max_m3h']:.1f}",
        ]
    )
    printed(
        [
            number,
            unit,
            f"{outdoor:.2f}",
            *[f"{v:.1f}" for k, v in separate.items() if k != "lps"],
            "Proposed"
            if key in spec.get("ventilation", {}).get("rooms", [])
            else "Not routed",
        ]
    )
    return dict(
        cases=rows,
        design=demand,
        required=required,
        separate=separate,
        people=count,
        disputes=envelope["unresolved_walls"],
        unassigned_openings=envelope["unassigned_openings"],
        thermal_verified=False,
        ventilation_delivered=False,
    )
