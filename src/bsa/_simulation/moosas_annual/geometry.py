"""Audit the receiving engine's zone, wall net areas, window hosts and normals."""

from math import atan2, degrees, dist, isclose

from ..readback.prism_faces import surfaces


def surface_name(index):
    return f"SPACE-1-FACE-SPACE-1-{index}"


def window_name(index, uid):
    return surface_name(index) + "-" + uid.upper() + "-0"


def _equal(actual, expected, label):
    if not isclose(actual, expected, rel_tol=1e-6, abs_tol=1e-5):
        raise ValueError("EnergyPlus geometry mismatch for " + label)


def _normal(loop):
    a, b = loop[:2]
    return degrees(atan2(b[1] - a[1], a[0] - b[0])) % 360


def _check(s, kind, area, net, tilt, azimuth=None):
    if s["ClassName"] != kind:
        raise ValueError("Wrong receiving surface type for " + s["SurfaceName"])
    for key, value in (("Area", net), ("GrossArea", area), ("Tilt", tilt)):
        _equal(s[key], value, kind + " " + key)
    if azimuth is not None:
        _equal((s["Azimuth"] - azimuth + 180) % 360, 180, kind + " azimuth")


def _datum(zone, rows, shape, geometry):
    # Match zone coordinates reported by the receiving solver, not just IDF inputs.
    xmin, ymin, xmax, ymax = shape.bounds
    height = geometry["height_m"]
    expected = dict(
        OriginX=0,
        OriginY=0,
        OriginZ=-geometry["floor_m"],
        MinimumX=xmin,
        MaximumX=xmax,
        MinimumY=ymin,
        MaximumY=ymax,
        MinimumZ=0,
        MaximumZ=height,
        CentroidZ=height / 2,
        CeilingHeight=height,
        Multiplier=1,
        ListMultiplier=1,
        RelNorth=0,
    )
    for field, target in expected.items():
        value = zone[field]
        if not isinstance(value, (float, int)) or not isclose(value, target, abs_tol=1e-5, rel_tol=0):
            raise ValueError("EnergyPlus zone differs in " + field)
    for surface in rows:
        actual = tuple(surface[key] for key in ("ExtBoundCond", "ExtSolar", "ExtWind"))
        exposure = (-1, 0, 0) if surface["ClassName"] == "Floor" else (0, 1, 1)
        if actual != exposure:
            raise ValueError("EnergyPlus boundary mismatch for " + surface["SurfaceName"])
    return dict(
        zone_origin_z_m=zone["OriginZ"],
        ceiling_height_m=zone["CeilingHeight"],
        floor_z_m=zone["MinimumZ"],
        roof_z_m=zone["MaximumZ"],
        centroid_z_m=zone["CentroidZ"],
    )


def measure(db, geometry):
    from shapely import from_wkt

    zones = db.execute("SELECT * FROM Zones").fetchall()
    if len(zones) != 1 or zones[0]["ZoneName"] != "SPACE-1":
        raise ValueError("Expected one thermal zone in the native SQL")
    zone = zones[0]
    _equal(zone["FloorArea"], geometry["area_m2"], "floor")
    _equal(zone["Volume"], geometry["volume_m3"], "volume")
    rows = db.execute("SELECT * FROM Surfaces").fetchall()
    inventory = {r["SurfaceName"]: r for r in rows}
    if len(rows) != len(inventory) or any(r["ZoneIndex"] != zone["ZoneIndex"] for r in rows):
        raise ValueError("Duplicate surface or unexpected thermal zone")
    shape = from_wkt(geometry["boundary"])
    datum = _datum(zone, rows, shape, geometry) if "idf_zone_origin_z_m" in geometry else {}
    floor = geometry["floor_m"]
    window_checks = {}
    wall_area = 0.0
    for i, (kind, vertices) in enumerate(surfaces(shape, floor, floor + geometry["height_m"])):
        name = surface_name(i)
        s = inventory.pop(name, None)
        if s is None:
            raise ValueError("Missing receiving surface: " + name)
        if kind != "wall":
            role, tilt = ("Floor", 180) if kind == "floor" else ("Roof", 0)
            _check(s, role, shape.area, shape.area, tilt)
            continue
        size = dist(*vertices[:2]) * geometry["height_m"]
        azimuth = _normal(vertices)
        net = size
        for uid, w in geometry["openings"].items():
            if w["face"] != i:
                continue
            glass = inventory.pop(window_name(i, uid), None)
            if glass is None or glass["BaseSurfaceIndex"] != s["SurfaceIndex"]:
                raise ValueError("Window missing or attached to a different wall: " + uid)
            area = w["area_m2"]
            _check(glass, "Window", area, area, 90, azimuth)
            _equal(glass["Width"], dist(*w["polygon_m"][:2]), uid + " width")
            _equal(glass["Height"], dist(*w["polygon_m"][1:3]), uid + " height")
            net -= area
            window_checks[uid] = dict(wall=name, area_m2=glass["Area"], azimuth_deg=glass["Azimuth"])
        _check(s, "Wall", size, net, 90, azimuth)
        wall_area += s["Area"]
    if inventory or window_checks.keys() != geometry["openings"].keys():
        raise ValueError("Unexpected EnergyPlus envelope or window inventory")
    return dict(
        floor_m2=zone["FloorArea"],
        volume_m3=zone["Volume"],
        net_wall_m2=wall_area,
        windows=window_checks,
        **datum,
    )
