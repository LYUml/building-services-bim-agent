"""Check the single-zone envelope against its source and declared exposures."""

from math import dist, isclose


def _zone(idf, geometry, *, set_height=False):
    """Keep surveyed vertices in project coordinates. EP uses physical height above grade."""
    (rules,) = idf.idfobjects["GLOBALGEOMETRYRULES"]
    (zone,) = idf.idfobjects["ZONE"]
    if (
        rules.Coordinate_System.lower() != "relative"
        or zone.Name != "Space-1"
        or any(float(v) != 0 for v in (zone.X_Origin, zone.Y_Origin, zone.Direction_of_Relative_North))
        or float(zone.Multiplier) != 1
    ):
        raise ValueError("Expected one unrotated relative-coordinate IDF zone")
    origin = geometry["idf_zone_origin_z_m"]
    if set_height:
        if float(zone.Z_Origin) != 0:
            raise ValueError("Unexpected origin in the upstream IDF")
        prior = float(zone.Ceiling_Height)
        zone.Z_Origin = origin
        zone.Ceiling_Height = geometry["height_m"]
    expected = dict(
        Ceiling_Height=geometry["height_m"],
        Floor_Area=geometry["area_m2"],
        Volume=geometry["volume_m3"],
        Z_Origin=-geometry["floor_m"],
    )
    for field, target in expected.items():
        if not isclose(float(getattr(zone, field)), target, abs_tol=1e-6, rel_tol=0):
            raise ValueError("IDF thermal zone differs in " + field)
    if set_height:
        return dict(
            upstream_ceiling_height_m=prior,
            ceiling_height_m=float(zone.Ceiling_Height),
            ground_contact_datum_m=geometry["floor_m"],
            zone_origin_z_m=origin,
        )


def bind(idf, geometry):
    if "idf_zone_origin_z_m" not in geometry:
        return {}
    return _zone(idf, geometry, set_height=True)


def oriented(actual, expected, tolerance=1e-6):
    """A different starting vertex is fine. Reversed winding changes thermal exposure."""
    if not expected or len(actual) != len(expected):
        return False
    matches = [i for i, p in enumerate(actual) if dist(p, expected[0]) <= tolerance]
    if len(matches) != 1:
        return False
    start = matches[0]
    return all(dist(actual[(i + start) % len(actual)], p) <= tolerance for i, p in enumerate(expected))


def check(idf, geometry):
    """Check surface order, identities, exposures and project vertices after writing."""
    (rules,) = idf.idfobjects["GLOBALGEOMETRYRULES"]
    if rules.Vertex_Entry_Direction.lower() != "counterclockwise":
        raise ValueError("Unexpected IDF vertex direction")
    if "idf_zone_origin_z_m" in geometry:
        _zone(idf, geometry)
    expected = dict(geometry["idf_faces"])
    for obj in idf.idfobjects["BUILDINGSURFACE:DETAILED"]:
        role = obj.Surface_Type.lower()
        actual = (obj.Outside_Boundary_Condition.lower(), obj.Sun_Exposure.lower(), obj.Wind_Exposure.lower())
        condition = (
            ("ground", "nosun", "nowind") if role == "floor" else ("outdoors", "sunexposed", "windexposed")
        )
        if actual != condition or obj.Zone_Name != "Space-1":
            raise ValueError(f"Unexpected IDF exposure or zone on {obj.Name}")
        kind, vertices = expected.pop(obj.Name, (None, ()))
        if role != kind or not oriented(list(obj.coords), vertices):
            raise ValueError(
                f"IDF surface does not match the measured room and its outward normal: {obj.Name}"
            )
    if expected:
        raise ValueError("Saved IDF omitted an envelope surface")
