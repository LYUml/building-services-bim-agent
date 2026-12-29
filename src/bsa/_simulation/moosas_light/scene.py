"""Inspect only the restricted optical scene emitted by the pinned room exporter."""

import re
from math import isclose

from ..daylight_analysis import envelope
from . import sky


def _material(values, spec, glass):
    if len(set(values[:3])) != 1 or not 0 <= values[0] <= 1:
        raise ValueError("Expected a neutral optical material")
    value = values[0]
    if glass:
        # Sum the internal reflections between two air/glass faces to recover
        # normal transmittance from Radiance internal transmission.
        r = ((1.52 - 1) / (1.52 + 1)) ** 2
        vlt = value * (1 - r) ** 2 / (1 - (r * value) ** 2)
        if not isclose(vlt, spec["visible_transmittance"], abs_tol=1e-6, rel_tol=0):
            raise ValueError("Glass transmissivity differs from the declared visible transmittance")
        return dict(**spec, transmissivity=value, recovered_transmittance=vlt)
    if values[3:] != (0, 0) or value != spec["visible_reflectance"]:
        raise ValueError("Opaque material differs from the declared diffuse reflectance")
    return spec


def meshes(tokens, optics, geometry):
    """Recover optical triangles in the actual material order of the emitted file."""
    faces, glazing, properties = {}, {}, {}
    names = set()
    for i, spec in enumerate(optics):
        uid = spec["uid"]
        glass = uid in geometry["openings"]
        prop = "visible_transmittance" if glass else "visible_reflectance"
        if (
            uid in properties
            or prop not in spec
            or spec["source"] != "template"
            or spec["assumed"] is not False
        ):
            raise ValueError("Unsupported or duplicate room optical property")
        label, size = f"mat_{i}", 3 if glass else 5
        if tokens[:6] != ["void", "glass" if glass else "plastic", label, "0", "0", str(size)]:
            raise ValueError("Missing or unexpected Radiance material")
        properties[uid] = _material(sky.numbers(tokens[6 : 6 + size], size), spec, glass)
        tokens = tokens[6 + size :]
        triangles = []
        while tokens and tokens[0] == label:
            if (
                len(tokens) < 15
                or tokens[1] != "polygon"
                or tokens[3:6] != ["0", "0", "9"]
                or not re.fullmatch(rf"{i}_[0-9]+_[0-9]+", tokens[2])
                or tokens[2] in names
            ):
                raise ValueError("Invalid optical triangle definition")
            names.add(tokens[2])
            vertices = sky.numbers(tokens[6:15], 9)
            triangles.append([vertices[:3], vertices[3:6], vertices[6:]])
            tokens = tokens[15:]
        if glass:
            glazing[uid] = triangles
        elif re.fullmatch(r"face-Space-1-(0|[1-9][0-9]*)", uid):
            faces[int(uid.rsplit("-", 1)[1])] = triangles
        else:
            raise ValueError("Unrecognized optical face")
    if tokens:
        raise ValueError("Unexpected trailing Radiance primitive")
    return dict(materials=properties, geometry=envelope.measure(geometry, faces, glazing))


def inspect(scene, request, optics):
    tokens, weather = sky.inspect(scene.decode("ascii"), request)
    return dict(sky=weather, **meshes(tokens, optics, request["geometry"]))
