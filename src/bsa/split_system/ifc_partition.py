"""Trace source wall layers to full-height interior thermal faces."""

from math import isfinite

import shapely as sh

from .ifc_faces import GRID


def _si_density(unit):
    if (
        not unit
        or not unit.is_a("IfcDerivedUnit")
        or unit.UnitType != "MASSDENSITYUNIT"
    ):
        return False
    parts = unit.Elements
    return (
        len(parts) == 2
        and all(p.Unit.is_a("IfcSIUnit") for p in parts)
        and {(p.Unit.Name, p.Unit.Prefix, p.Exponent) for p in parts}
        == {("GRAM", "KILO", 1), ("METRE", None, -3)}
    )


def _density(material, default):
    values = [
        p
        for group in getattr(material, "HasProperties", ())
        if group.Name in ("Thermal", "Pset_MaterialCommon")
        for p in getattr(group, "Properties", ())
        if p.is_a("IfcPropertySingleValue") and p.Name in ("Density", "MassDensity")
    ]
    if len(values) != 1:
        return None
    p = values[0]
    v = p.NominalValue
    if (
        v
        and v.is_a("IfcMassDensityMeasure")
        and _si_density(p.Unit or default)
        and isfinite(v.wrappedValue)
        and v.wrappedValue > 0
    ):
        return dict(density_step=p.id(), kg_m3=v.wrappedValue)
    return None


def _assembly(wall, scale, density):
    from ifcopenshell.util.element import get_material

    usage = get_material(wall)
    if (
        not usage
        or not usage.is_a("IfcMaterialLayerSetUsage")
        or usage.LayerSetDirection != "AXIS2"
    ):
        return dict(reason="No transverse wall layer usage")
    layers = []
    for layer in usage.ForLayerSet.MaterialLayers:
        mat = layer.Material
        rho = _density(mat, density) if mat else None
        depth = layer.LayerThickness * scale
        if (
            not rho
            or not mat.Name
            or not isfinite(depth)
            or depth <= 0
            or layer.IsVentilated
            or layer.is_a("IfcMaterialLayerWithOffsets")
        ):
            return dict(reason="Check solid layers, offsets and SI density")
        layers.append(
            dict(
                name=mat.Name,
                material_step=mat.id(),
                layer_step=layer.id(),
                depth_m=depth,
                **rho,
            )
        )
    if not layers or len(layers) > 10:
        return dict(reason="Check layer count")
    return dict(usage_step=usage.id(), layers=layers)


def selected(m):
    return {
        r["wall"]
        for source in m["ifc_rooms"].values()
        for r in source.get("wall_boundaries", ())
        if r["kind"] == "PHYSICAL" and r["boundary"] == "INTERNAL"
    }


def screen(path, m, scale):
    import ifcopenshell

    doc = ifcopenshell.open(str(path))
    units = doc.by_type("IfcProject")[0].UnitsInContext.Units
    densities = [u for u in units if getattr(u, "UnitType", None) == "MASSDENSITYUNIT"]
    default = densities[0] if len(densities) == 1 else None
    return dict(
        ifc_sha256=m["ifc_sha256"],
        field_verified=False,
        walls={
            g: _assembly(doc.by_guid(g), scale, default) for g in sorted(selected(m))
        },
    )


def contacts(m, rooms):
    """Reject partial, overlapping and virtual runs. Keep gross host area at doors."""
    walls = {e["guid"]: e for e in m["elements"] if e["kind"] == "WALL" and "guid" in e}
    for r in rooms:
        refs = m["ifc_rooms"][r["id"]].get("wall_boundaries", ())
        guids = sorted(
            {
                u["wall"]
                for u in refs
                if u["kind"] == "PHYSICAL" and u["boundary"] == "INTERNAL"
            }
        )
        faces = {}
        for guid in guids:
            w = walls[guid]
            if (
                w["floor"] == r["floor"]
                and w["z"] <= r["z"] + GRID
                and w["z"] + w["h"] >= r["z"] + r["h"] - GRID
            ):
                faces[guid] = sh.from_wkt(w["wkt"])
        for i, e in enumerate(r["edges"]):
            if e["out"]:
                continue
            edge = sh.LineString([e["a"], e["b"]])
            cuts = {
                g: segment
                for g, w in faces.items()
                if (segment := sh.intersection(edge, w, grid_size=GRID)).length > GRID
            }
            length = sh.union_all(list(cuts.values()), grid_size=GRID).length
            total = sum(x.length for x in cuts.values())
            ok = (
                cuts
                and abs(length - edge.length) <= 2 * GRID
                and abs(total - length) <= 2 * GRID
            )
            yield (
                r["key"] + "W" + str(i),
                dict(
                    zone=r["key"],
                    walls=list(cuts),
                    area_m2=edge.length * r["h"],
                    contact_m=length,
                    length_m=edge.length,
                    **(
                        {}
                        if ok
                        else dict(reason="Incomplete or overlapping wall contact")
                    ),
                ),
            )
