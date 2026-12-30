"""Independent receiving checks using EnergyPlus 26.1 construction and material tables."""

from collections import defaultdict
from math import fsum, isclose

from ..moosas_case.native import material_refs as refs
from ..opaque_assembly import properties
from .geometry import window_name

# EnergyPlus v26.1.0 src/EnergyPlus/Material.hh SurfaceRoughness, starting at zero.
ROUGHNESS = ("VeryRough", "Rough", "MediumRough", "MediumSmooth", "Smooth", "VerySmooth")


def _equal(actual, expected, field):
    if type(actual) not in (int, float) or not isclose(actual, expected, rel_tol=1e-9, abs_tol=1e-10):
        raise ValueError("EnergyPlus layer discrepancy: " + field)


def _solid(layer, role, index, expected):
    if (
        layer["Name"] != refs.layer(role, index)
        or layer["MaterialType"] != 0
        or layer["ROnly"] != 0
        or layer["Roughness"] != ROUGHNESS.index(expected["roughness"])
    ):
        raise ValueError("Changed opaque layer, order or roughness: " + role)
    resistance, capacity = properties([expected])
    for key, value in dict(
        Resistance=resistance,
        Thickness=expected["thickness_m"],
        Density=expected["density_kg_m3"],
        SpecHeat=expected["specific_heat_j_kgk"],
        Conductivity=expected["conductivity_w_mk"],
    ).items():
        _equal(layer[key], value, layer["Name"] + " " + key)
    return dict(
        material=layer["Name"],
        outside_in=index,
        source=expected["source"],
        thickness_m=layer["Thickness"],
        conductivity_w_mk=layer["Conductivity"],
        density_kg_m3=layer["Density"],
        specific_heat_j_kgk=layer["SpecHeat"],
        resistance_m2k_w=layer["Resistance"],
        heat_capacity_j_m2k=capacity,
    )


def _opaque(obj, items, role, expected):
    layers = expected["layers"]
    if (
        obj["TypeIsWindow"]
        or len(items) != len(layers)
        or obj["OutsideRoughness"] != ROUGHNESS.index(layers[0]["roughness"])
    ):
        raise ValueError("Unexpected EnergyPlus opaque construction: " + role)
    for prefix, layer in (("Outside", layers[0]), ("Inside", layers[-1])):
        for column, field in (("Vis", "visible"), ("Solar", "solar"), ("Thermal", "thermal")):
            _equal(
                obj[prefix + "Absorp" + column],
                layer[field + "_absorptance"],
                role + " " + prefix + " " + column,
            )
    checked = [_solid(item, role, i, src) for i, (item, src) in enumerate(zip(items, layers, strict=True), 1)]
    resistance = fsum(item["resistance_m2k_w"] for item in checked)
    _equal(obj["Uvalue"], 1 / resistance, role + " conductance without films")
    return dict(
        construction=obj["Name"],
        source=expected["source"],
        layers=checked,
        layer_conductance_w_m2k=obj["Uvalue"],
        layer_resistance_m2k_w=resistance,
        heat_capacity_j_m2k=fsum(item["heat_capacity_j_m2k"] for item in checked),
    )


def _inventory(db):
    by_name = {}
    by_index = {}
    grouped = defaultdict(list)
    materials = {r["MaterialIndex"]: r for r in db.execute("SELECT * FROM Materials")}
    for obj in db.execute("SELECT * FROM Constructions"):
        key, name = obj["ConstructionIndex"], obj["Name"]
        if name in by_name or key in by_index:
            raise ValueError("Duplicate EnergyPlus construction")
        by_name[name] = obj
        by_index[key] = name
    for row in db.execute("SELECT * FROM ConstructionLayers ORDER BY ConstructionIndex,LayerIndex"):
        name = by_index.get(row["ConstructionIndex"])
        layer = materials.pop(row["MaterialIndex"], None)
        if not name or layer is None or row["LayerIndex"] != len(grouped[name]) + 1:
            raise ValueError("Unresolved or repeated EnergyPlus layer reference")
        grouped[name].append(layer)
    if materials or any(c["TotalLayers"] != len(grouped[k]) for k, c in by_name.items()):
        raise ValueError("Unexpected EnergyPlus material inventory")
    return by_name, grouped, by_index


def _receivers(db, geometry, names):
    """Relate each construction to the verified thermal surface, including the exact opening mark."""
    spec = geometry["energyplus_envelope"]
    expected = {window_name(pane["face"], uid): uid for uid, pane in geometry["openings"].items()}
    uses = {}
    marks = {}
    for row in db.execute("SELECT * FROM Surfaces ORDER BY SurfaceIndex"):
        surface = row["SurfaceName"]
        if row["ClassName"] == "Window":
            uid = expected.pop(surface, None)
            if not uid:
                raise ValueError("Unexpected EnergyPlus window reference")
            construction = refs.window(uid, spec)
            marks[uid] = surface
        else:
            role = refs.ROLES.get(row["ClassName"])
            if role is None:
                raise ValueError("Unexpected EnergyPlus receiver")
            construction = refs.opaque(role)
        if names.get(row["ConstructionIndex"]) != construction or surface in uses:
            raise ValueError("Wrong EnergyPlus construction assignment on " + surface)
        uses[surface] = construction
    if expected or set(uses.values()) != set(names.values()):
        raise ValueError("Missing or unassigned EnergyPlus constructions")
    return uses, marks


def check(db, geometry):
    from .fenestration import window

    spec = geometry["energyplus_envelope"]
    inventory, layers, names = _inventory(db)
    receivers, marks = _receivers(db, geometry, names)
    opaque = {}
    for role, assembly in spec["opaque_constructions"].items():
        key = refs.opaque(role)
        if key not in inventory:
            raise ValueError("Missing opaque construction in EnergyPlus SQL")
        opaque[role] = _opaque(inventory[key], layers[key], role, assembly)
    windows = {}
    for uid, row in marks.items():
        key = refs.window(uid, spec)
        obj = inventory[key]
        items = layers[key]
        if (
            obj["TypeIsWindow"] != 1
            or obj["TotalGlassLayers"] != 1
            or len(items) != 1
            or items[0]["Name"] != refs.glass(uid, spec)
            or items[0]["MaterialType"] != 10
        ):
            raise ValueError("Expected one equivalent simple glazing layer for " + uid)
        windows[uid] = window(db, row, obj, items[0], geometry["openings"][uid], spec["windows"][uid])
    return dict(
        schema=spec["schema"],
        basis=spec["basis"],
        source="model",
        surface_constructions=receivers,
        opaque=opaque,
        windows=windows,
        scope="Opaque conductance excludes films. Glass declarations include films. The fenestration report gives the solver's equivalent glazing properties.",
    )
