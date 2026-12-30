"""Assign the model's declared envelope to the annual copy. Preserve upstream.idf."""

from math import isclose

from . import material_refs as refs

OPAQUE = "MATERIAL"
GLASS = "WINDOWMATERIAL:SIMPLEGLAZINGSYSTEM"
CONSTRUCTION = "CONSTRUCTION"
SURFACE = "BUILDINGSURFACE:DETAILED"
SOLID_FIELDS = {
    "Roughness": "roughness",
    "Thickness": "thickness_m",
    "Conductivity": "conductivity_w_mk",
    "Density": "density_kg_m3",
    "Specific_Heat": "specific_heat_j_kgk",
    "Thermal_Absorptance": "thermal_absorptance",
    "Solar_Absorptance": "solar_absorptance",
    "Visible_Absorptance": "visible_absorptance",
}
GLASS_FIELDS = {
    "UFactor": "u_factor_w_m2k",
    "Solar_Heat_Gain_Coefficient": "solar_heat_gain_coefficient",
    "Visible_Transmittance": "visible_transmittance",
}


def _fields(values, mapping):
    return {field: values[key] for field, key in mapping.items()}


def _definitions(spec):
    for role in sorted(spec["opaque_constructions"]):
        assembly = spec["opaque_constructions"][role]
        layers = []
        for i, item in enumerate(assembly["layers"], 1):
            name = refs.layer(role, i)
            yield OPAQUE, name, _fields(item, SOLID_FIELDS)
            layers.append(name)
        yield (
            CONSTRUCTION,
            refs.opaque(role),
            {"Outside_Layer" if i == 1 else f"Layer_{i}": name for i, name in enumerate(layers, 1)},
        )
    for uid in sorted(spec["windows"]):
        material = refs.glass(uid, spec)
        yield GLASS, material, _fields(spec["windows"][uid], GLASS_FIELDS)
        yield CONSTRUCTION, refs.window(uid, spec), {"Outside_Layer": material}


def _assignments(idf, windows, spec):
    for face in idf.idfobjects[SURFACE]:
        role = refs.ROLES.get(face.Surface_Type.title())
        if role is None:
            raise ValueError("Unrecognized EnergyPlus surface role")
        yield face, refs.opaque(role)
    for uid, pane in windows.items():
        yield pane, refs.window(uid, spec)


def assign(idf, windows, spec):
    from MoosasPy.model.io.idf.materials import prune_unused_constructions_and_materials

    for kind, name, fields in _definitions(spec):
        if any(old.Name.upper() == name for old in idf.idfobjects[kind]):
            raise ValueError("Annual IDF property name already present: " + name)
        idf.newidfobject(kind, Name=name, **fields)
    for item, construction in _assignments(idf, windows, spec):
        item.Construction_Name = construction
    prune_unused_constructions_and_materials(idf)


def check(idf, windows, spec):
    """Inspect assigned values and ordered layer references in the saved Eppy model."""
    objects = {}
    for kind in (CONSTRUCTION, OPAQUE, GLASS):
        for obj in idf.idfobjects[kind]:
            if obj.Name in objects:
                raise ValueError("Duplicate annual construction or layer")
            objects[obj.Name] = (kind, obj)
    for kind, name, fields in _definitions(spec):
        actual, item = objects.pop(name, (None, None))
        if actual != kind:
            raise ValueError("Missing annual material or construction " + name)
        for key, value in fields.items():
            saved = getattr(item, key)
            matches = (
                saved == value
                if isinstance(value, str)
                else isclose(float(saved), value, rel_tol=1e-10, abs_tol=1e-12)
            )
            if not matches:
                raise ValueError(f"Changed annual IDF property {name}.{key}")
        if kind == CONSTRUCTION and [v for v in item.obj[2:] if v] != list(fields.values()):
            raise ValueError("Changed annual layer sequence on " + name)
    if objects:
        raise ValueError("Unexpected template construction or material in annual copy")
    assigned = {}
    for item, name in _assignments(idf, windows, spec):
        if item.Construction_Name != name:
            raise ValueError("Changed annual construction on " + item.Name)
        assigned[item.Name] = name
    return dict(
        schema=spec["schema"],
        source="model",
        saved_properties_match=True,
        surface_constructions=assigned,
        opaque_layers=sum(len(a["layers"]) for a in spec["opaque_constructions"].values()),
        simple_glazing_systems=len(windows),
    )
