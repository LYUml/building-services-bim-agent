"""SI layer checks shared by model exchange and energy model authoring."""

from math import fsum, isfinite

ROUGHNESS = frozenset({"VeryRough", "Rough", "MediumRough", "MediumSmooth", "Smooth", "VerySmooth"})
ABSORPTANCE = ("thermal_absorptance", "solar_absorptance", "visible_absorptance")
MASSIVE = ("thickness_m", "conductivity_w_mk", "density_kg_m3", "specific_heat_j_kgk")
RESISTANCE = ("resistance_m2k_w",)
COMMON = frozenset(("name", "source", "type", "roughness", *ABSORPTANCE))


def _text(value):
    return isinstance(value, str) and value.strip()


def _layer(layer):
    if not isinstance(layer, dict) or layer.get("type") not in ("massive", "resistance"):
        raise ValueError("explicit massive or resistance opaque layer required")
    physical = MASSIVE if layer["type"] == "massive" else RESISTANCE
    if set(layer) != COMMON.union(physical):
        raise ValueError("exact opaque material fields required")
    if (
        not all(_text(layer[k]) for k in ("name", "source", "roughness"))
        or layer["roughness"] not in ROUGHNESS
    ):
        raise ValueError("opaque material name/source/roughness required")
    for key in (*physical, *ABSORPTANCE):
        v = layer[key]
        if type(v) not in (int, float) or not isfinite(v):
            raise ValueError("finite opaque material properties required")
        if key in physical and (
            v <= 0 or key == "specific_heat_j_kgk" and v < 100 or key == "resistance_m2k_w" and v < 0.001
        ):
            raise ValueError("invalid opaque material physical property")
        if key in ABSORPTANCE and (not 0 <= v <= 1 or key == "thermal_absorptance" and not 0 < v <= 0.99999):
            raise ValueError("invalid opaque material absorptance")


def properties(layers):
    """Layer-only resistance in m2 K/W and heat capacity per area in J/(m2 K)."""
    resistance = fsum(
        layer["thickness_m"] / layer["conductivity_w_mk"]
        if layer["type"] == "massive"
        else layer["resistance_m2k_w"]
        for layer in layers
    )
    capacity = fsum(
        layer["thickness_m"] * layer["density_kg_m3"] * layer["specific_heat_j_kgk"]
        for layer in layers
        if layer["type"] == "massive"
    )
    return resistance, capacity


def validate(assembly):
    if (
        not isinstance(assembly, dict)
        or set(assembly) != {"source", "layers"}
        or not _text(assembly["source"])
    ):
        raise ValueError("opaque construction source and layers required")
    layers = assembly["layers"]
    if not isinstance(layers, list) or not 1 <= len(layers) <= 10:
        raise ValueError("one to ten outside-to-inside opaque layers required")
    for layer in layers:
        _layer(layer)
    try:
        r, c = properties(layers)
        if not isfinite(r) or r <= 0 or not isfinite(1 / r) or not isfinite(c):
            raise ValueError()
    except (ValueError, OverflowError, ZeroDivisionError) as exc:
        raise ValueError("nonfinite opaque assembly properties") from exc
    return assembly
