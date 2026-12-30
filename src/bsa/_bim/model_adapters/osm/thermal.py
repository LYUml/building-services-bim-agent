"""Read assigned constructions and physical values from the reopened SDK model."""

from ..gbxml.envelope.spec import SCHEMA, SCOPE, validate
from . import features as attr


def _source(item):
    return attr.feature(item, attr.SOURCE, required=True)


def _material(layer, suffix):
    mat = attr.get(layer.to_StandardOpaqueMaterial(), "physical opaque material")
    if attr.ref(mat) != "M-" + suffix:
        raise ValueError("Incorrect OSM layer order")
    return dict(
        type="massive",
        name=attr.feature(mat, "displayName", required=True),
        source=_source(mat),
        roughness=mat.roughness(),
        thickness_m=mat.thickness(),
        conductivity_w_mk=mat.thermalConductivity(),
        density_kg_m3=mat.density(),
        specific_heat_j_kgk=mat.specificHeat(),
        thermal_absorptance=mat.thermalAbsorptance(),
        solar_absorptance=mat.solarAbsorptance(),
        visible_absorptance=mat.visibleAbsorptance(),
    )


def _assembly(face, role):
    part = attr.construction(face)
    if attr.ref(part) != "C-" + role:
        raise ValueError("Unexpected OSM construction on " + attr.ref(face))
    return dict(
        source=_source(part),
        layers=[_material(layer, f"{role}-{i}") for i, layer in enumerate(part.layers(), 1)],
    )


def _window(pane, index):
    part = attr.construction(pane)
    if (
        attr.ref(pane) != f"Opening-{index}"
        or attr.ref(part) != f"Glass-{index}"
        or part.numLayers() != 1
        or pane.numberofShadingControls()
    ):
        raise ValueError("Changed OSM opening, glass or shading")
    layer = attr.get(part.layers()[0].to_SimpleGlazing(), "simple glass")
    return dict(
        source=_source(part),
        opening_type=pane.subSurfaceType(),
        u_factor_w_m2k=layer.uFactor(),
        solar_heat_gain_coefficient=layer.solarHeatGainCoefficient(),
        visible_transmittance=attr.get(layer.visibleTransmittance(), "visible transmittance"),
    )


def _assemblies(model):
    opaque = {}
    types = {"Wall": "exterior_wall", "Floor": "floor", "RoofCeiling": "roof"}
    for face in model.getSurfaces():
        role = types.get(face.surfaceType())
        if role is None:
            raise ValueError("Unsupported OSM face in an isolated envelope")
        exposure = (face.outsideBoundaryCondition(), face.sunExposure(), face.windExposure())
        required = (
            ("Ground", "NoSun", "NoWind") if role == "floor" else ("Outdoors", "SunExposed", "WindExposed")
        )
        if exposure != required:
            raise ValueError("Unexpected OSM boundary conditions")
        item = _assembly(face, role)
        if opaque.setdefault(role, item) != item:
            raise ValueError("Inconsistent OSM construction on " + role)
    if sum(len(a["layers"]) for a in opaque.values()) != len(model.getStandardOpaqueMaterials()):
        raise ValueError("Unexpected OSM material count")
    return opaque


def audit(model, neutral, native, evidence):
    """The transfer profile covers just one unshaded zone. Compare the saved physical objects."""
    if len(neutral.spaces) != 1 or len(model.getThermalZones()) != 1:
        raise ValueError("Expected one OSM space and one thermal zone")
    room = neutral.spaces[0]
    item = model.getSpaces()[0]
    building = model.getBuilding()
    zone = attr.get(item.thermalZone(), "thermal zone")
    if (
        attr.ref(item) != "Space-1"
        or attr.ref(zone) != "Zone-1"
        or item.multiplier() != 1
        or not item.partofTotalFloorArea()
        or building.northAxis() != 0
        or model.getShadingSurfaces()
        or evidence["quantity_conflicts"]
        or evidence["openstudio"]["warnings"]
    ):
        raise ValueError("Changed OSM space, exposure, area or volume")
    panes = sorted(model.getSubSurfaces(), key=attr.uid)
    windows = {attr.uid(p): _window(p, i) for i, p in enumerate(panes, 1)}
    if len(windows) != len(model.getSimpleGlazings()) or len(model.getConstructions()) != len(windows) + 3:
        raise ValueError("Unexpected OSM construction or glazing count")
    spec = dict(
        schema=SCHEMA,
        basis=attr.feature(building, attr.BASIS, required=True),
        space_uid=room.uid,
        scope=SCOPE,
        north="+Y",
        ground_elevation_m=room.loops_m[0][0][2],
        opaque_constructions=_assemblies(model),
        windows=windows,
    )
    native[room.uid]["envelope"] = validate(neutral, spec)
    evidence["gbxml_sha256"] = attr.feature(building, attr.ORIGIN, required=True)
