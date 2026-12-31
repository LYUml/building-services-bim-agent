"""Derive the wall-side positions of DX and drain taps from cabinet coordinates."""

from copy import deepcopy
import math

from . import design_fields, routed_piping


def validate_taps(kind, g):
    if set(g) & {"target", "passage", "cooling_kw_th"}:
        raise ValueError("Plant marks, passages and drain capacity are derived")
    for code in ("C",) if kind == "drain" else ("L", "G"):
        dim = g[code]
        design_fields.fields(
            dim,
            "offset_m nominal_mm bore_mm od_mm insulation_mm",
            "height_offset_m",
        )
        for value in (dim["offset_m"], dim.get("height_offset_m", 0)):
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError("Specify finite connection offsets")


def connections_at_wall(group, room, tag, node, cabinet, face, wall):
    c, s = math.cos(node["angle"]), math.sin(node["angle"])
    axis, sign = face
    result = {}
    for kind, label in (("dx", "OD"), ("drain", "AB")):
        if kind not in group:
            continue
        g = deepcopy(group[kind])
        g.update(
            target=label + tag, passage=dict(room=room["key"], wall_guid=wall["guid"])
        )
        if "via" in wall:
            g["passage"].update(via=deepcopy(wall["via"]), source=wall["basis"])
        if kind == "drain":
            g["cooling_kw_th"] = cabinet["cooling_w"] / 1000
        for code in ("C",) if kind == "drain" else ("L", "G"):
            d = g[code]
            lateral = d.pop("offset_m")
            height = d.pop("height_offset_m", 0.0)
            point = [lateral, lateral]
            point[axis] = sign * node["size"][axis] / 2
            u, v = point
            x, y, z = node["xyz"]
            d.update(
                mark=code + tag,
                tap_m=[x + c * u - s * v, y + s * u + c * v, z + height],
            )
        routed_piping.validate(tag, kind, g)
        result[kind] = g
    return result
