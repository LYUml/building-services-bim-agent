"""Explicit scenario inputs. North, ground and exposure cannot be inferred from a plan."""

from ....opaque_assembly import validate as validate_assembly
from ....readback import glazing
from ....readback.model import identifier, number
from ....readback.prism_faces import surfaces

SCHEMA = "bsa.gbxml-envelope/1"
SCOPE = "isolated_ground_floor"
ROLES = {"floor": "SlabOnGrade", "roof": "Roof", "exterior_wall": "ExteriorWall"}
PHYSICAL = {
    "thickness_m": ("Thickness", "Meters"),
    "conductivity_w_mk": ("Conductivity", "WPerMeterK"),
    "density_kg_m3": ("Density", "KgPerCubicM"),
    "specific_heat_j_kgk": ("SpecificHeat", "JPerKgK"),
}
FRACTIONS = {
    "thermal_absorptance": "ExtIR",
    "solar_absorptance": "ExtSolar",
    "visible_absorptance": "ExtVisible",
}
GLASS = {
    "u_factor_w_m2k": ("U-value", dict(unit="WPerSquareMeterK")),
    "solar_heat_gain_coefficient": ("SolarHeatGainCoeff", dict(unit="Fraction")),
    "visible_transmittance": ("Transmittance", dict(unit="Fraction", type="Visible", surfaceType="Both")),
}


def _label(value):
    label = identifier(value, "gbXML text")
    if any(0xD800 <= ord(c) <= 0xDFFF or c in "\ufffe\uffff" for c in label):
        raise ValueError("Invalid XML text")


def _keys(data, expected, name):
    if not isinstance(data, dict) or set(data) != set(expected):
        raise ValueError("Expected exact gbXML " + name)


def validate(model, spec):
    _keys(
        spec,
        (
            "schema",
            "basis",
            "scope",
            "space_uid",
            "north",
            "ground_elevation_m",
            "opaque_constructions",
            "windows",
        ),
        "envelope fields",
    )
    if spec["schema"] != SCHEMA or spec["scope"] != SCOPE or spec["north"] != "+Y":
        raise ValueError("Expected an isolated ground floor with +Y north")
    if len(model.spaces) != 1 or model.spaces[0].uid != spec["space_uid"]:
        raise ValueError("Select a single matching room for the gbXML envelope")
    space = model.spaces[0]
    for value in (model.frame, space.uid, space.number, space.name):
        if value is not None:
            _label(value)
    _label(spec["basis"])
    if space.height_m is None or len(space.loops_m) != 1 or not model.glazing:
        raise ValueError("Expected a uniform room with no shafts and measured net glass")
    if abs(number(spec["ground_elevation_m"]) - space.loops_m[0][0][2]) > glazing.EPSILON:
        raise ValueError("The assumed ground elevation must match the measured room floor")
    located = glazing.locate(model)[space.uid]
    _keys(spec["opaque_constructions"], ROLES, "opaque roles")
    for assembly in spec["opaque_constructions"].values():
        validate_assembly(assembly)
        _label(assembly["source"])
        for layer in assembly["layers"]:
            if layer["type"] != "massive":
                raise ValueError("gbXML envelope requires massive layers with explicit physical properties")
            _label(layer["name"])
            _label(layer["source"])
    _keys(spec["windows"], located, "window IDs")
    for uid, item in spec["windows"].items():
        _label(uid)
        _keys(item, ("source", "opening_type", *GLASS), "window properties")
        _label(item["source"])
        if item["opening_type"] not in ("FixedWindow", "OperableWindow"):
            raise ValueError("Choose a fixed or operable unframed window")
        for key in GLASS:
            if number(item[key], positive=True) > 1 and key != "u_factor_w_m2k":
                raise ValueError("Expected gbXML window fractions in (0, 1]")
    return spec


def faces(room):
    """Use the same wall numbering as the glass host check in every adapter."""
    names = {"floor": "floor", "ceiling": "roof", "wall": "exterior_wall"}
    z = room.loops_m[0][0][2]
    for index, (role, points) in enumerate(surfaces(glazing.canonical_footprint(room), z, z + room.height_m)):
        yield index, names[role], points
