"""Project two independently captured Revit formats into one model readback."""

from math import dist
from pathlib import Path

from ..readback import Element, Model, Port, Space
from ..readback.model import number, optional_point, point
from ..readback.sections import connector_axes, dot
from .base import Observation
from .revit_receipts import read_receipt

_ROLES = {
    "MechanicalEquipment": "equipment",
    "DuctTerminal": "terminal",
    "DuctCurves": "duct",
    "FlexDuctCurves": "flex_duct",
    "DuctAccessory": "accessory",
    "DuctFitting": "fitting",
    "PipeCurves": "pipe",
    "FlexPipeCurves": "pipe",
    "PipeFitting": "fitting",
    "PipeAccessory": "accessory",
}
_DIRECTIONS = {"In": "in", "Out": "out", "Bidirectional": "both"}
_SHAPES = {"Round": "round", "Rectangular": "rectangular", "Oval": "oval"}
_SERVICES = {"SupplyAir": "supply_air", "ReturnAir": "return_air", "ExhaustAir": "exhaust_air"}
_FITTINGS = {
    "TapAdjustable": "tap",
    "TapPerpendicular": "tap",
    "MultiPort": "multiport",
    **{x: x.lower() for x in ("Tee", "Elbow", "Union", "Transition", "Cross", "Wye", "Cap")},
}


def _scaled(value, divisor):
    return None if value is None else number(value) / divisor


def _metres(xyz):
    return None if xyz is None else tuple(v / 1000 for v in point(xyz))


def _port_id(value):
    if type(value) is not int or value < 0:
        raise ValueError("Invalid Revit connector id")
    return str(value)


def _service(kind):
    return _SERVICES.get(kind, kind) if kind and kind not in ("UndefinedSystemType", "Undefined") else None


def _width_axis(element, port):
    """Recover only the unsigned width direction proved by an axis-aligned duct box."""
    axis = element.get("path_mm")
    bounds = element.get("bounds_mm")
    sizes = port.get("size_mm")
    if (
        element["category"] != "OST_DuctCurves"
        or not axis
        or len(axis) != 2
        or not bounds
        or len(bounds) != 2
        or not sizes
        or len(sizes) != 2
    ):
        return None
    travel = [i for i in range(3) if abs(axis[0][i] - axis[1][i]) > 1e-5]
    if len(travel) != 1:
        return None
    widths = [i for i in range(3) if i not in travel]
    matches = [i for i in widths if abs(bounds[1][i] - bounds[0][i] - sizes[0]) < 1e-5]
    if len(matches) != 1:
        return None
    j = next(i for i in widths if i != matches[0])
    if abs(bounds[1][j] - bounds[0][j] - sizes[1]) > 1e-5:
        return None
    return tuple(1.0 if i == matches[0] else 0.0 for i in range(3))


def _port(p, owners, element):
    shape = _SHAPES.get(p.get("shape"))
    normal = optional_point(p.get("axis"))
    width = _width_axis(element, p) if shape == "rectangular" else None
    if "axes" in p:
        x, _, z = connector_axes(p["axes"])
        if normal and dist(normal, z) > 1e-6:
            raise ValueError("Revit connector basis contradicts the recorded normal")
        normal = z
        if shape in ("rectangular", "oval"):
            if width and abs(dot(width, x)) < 0.999999:
                raise ValueError("Revit connector width axis contradicts the duct extents")
            width = x
    return Port(
        id=_port_id(p["id"]),
        origin_m=_metres(p.get("xyz_mm")),
        normal=normal,
        width_axis=width,
        direction=_DIRECTIONS.get(p.get("direction")),
        service=_service(p.get("system_type")),
        shape=shape,
        size_m=tuple(number(s) / 1000 for s in p.get("size_mm") or ()) if shape else (),
        flow_l_s=p.get("flow_l_s"),
        connected=p["connected"],
        peers=tuple((owners.get(owner, f"outside:{owner}"), _port_id(port)) for owner, port in p["peers"]),
    )


def _element(e, ports, *, services):
    role = e["role"] if services else e["category"].removeprefix("OST_")
    return Element(
        uid=e["unique_id" if services else "uid"],
        role=_ROLES.get(role, "other"),
        mark=e.get("mark") or None,
        ports=tuple(ports),
        fitting=_FITTINGS.get(e.get("part_type")),
        origin_m=optional_point(e.get("origin_m")) if services else _metres(e.get("xyz_mm")),
        axis_m=tuple(point(x) for x in e.get("axis_m", ()))
        if services
        else tuple(_metres(x) for x in e.get("path_mm", ())),
        length_m=e.get("length_m") if services else _scaled(e.get("native_length_mm"), 1000),
        flow_l_s=_scaled(e.get("flow_m3h"), 3.6) if services else e.get("flow_l_s"),
    )


def _services_port(uid, p, ports):
    from ..plant.continuity import reciprocal

    shape = _SHAPES.get(p.get("shape"))
    sizes = [p.get("diameter_mm")] if shape == "round" else [p.get("width_mm"), p.get("height_mm")]
    peers = tuple((r["owner_unique_id"], _port_id(r["connector_id"])) for r in p["references"])
    # Retain the native IsConnectedTo, reciprocal-reference, domain, type and gap checks.
    known = any((r["owner_unique_id"], r["connector_id"]) in ports for r in p["references"])
    invalid = known and reciprocal((uid, p["id"]), ports) is None
    return Port(
        id=_port_id(p["id"]),
        origin_m=optional_point(p.get("origin_m")),
        normal=optional_point(p.get("normal")),
        width_axis=optional_point(p.get("width_axis")),
        direction=_DIRECTIONS.get(p.get("direction")),
        service=_service(p.get("classification")),
        system=p.get("system") or None,
        shape=shape,
        size_m=tuple(number(s) / 1000 for s in sizes) if shape and None not in sizes else (),
        flow_l_s=_scaled(p.get("flow_m3h"), 3.6),
        assigned_l_s=_scaled(p.get("assigned_flow_m3h"), 3.6),
        connected=p["physically_connected"],
        peers=peers,
        invalid_reference=invalid,
    )


def project(data, *, frame):
    """Map the observations only. Public file reads also require a bound native receipt."""
    schema = data["schema"]
    rows = data["elements"]
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate native element id")
    if schema == "bsa.air-design-observation/1":
        owners = {e["id"]: e["uid"] for e in rows}
        elements = tuple(_element(e, (_port(p, owners, e) for p in e["ports"]), services=False) for e in rows)
        spaces = tuple(
            Space(
                uid=r["uid"],
                number=r.get("number") or None,
                name=r.get("name") or None,
                area_m2=r.get("area_m2"),
                loops_m=tuple(tuple(_metres(x) for x in loop) for loop in r["loops_mm"]),
                height_m=_scaled(r.get("height_mm"), 1000),
            )
            for r in data["architecture"]["rooms"]
        )
        return Model(frame=frame, elements=elements, spaces=spaces)
    if schema != "reopened-services/1":
        raise ValueError("Unsupported Revit readback schema")
    ports = {(e["unique_id"], p["id"]): p for e in rows for p in e["connectors"]}
    elements = tuple(
        _element(e, (_services_port(e["unique_id"], p, ports) for p in e["connectors"]), services=True)
        for e in rows
    )
    return Model(frame=frame, elements=elements)


def read(source: Path, *, frame, host):
    from . import revit_floor

    data, evidence = read_receipt(source)
    model = project(data, frame=frame)
    native = {
        e.get("unique_id") or e["uid"]: dict(id=e["id"], kind=e.get("role") or e.get("category"))
        for e in data["elements"]
    }
    return Observation(
        model,
        dict(evidence, source_schema=data["schema"]),
        native,
        (
            "Replayed saved Revit inspection. Only recorded host fields and linked observations are available.",
        ),
        floor=revit_floor.project(data, model, evidence),
    )
