"""Geometry-first readback. Do not promote floor area or volume text into a measured height."""

from ...readback import Model, Space
from ...readback.room_shell import measure_shell
from ...source_refs import file_hash
from ..base import Observation
from ..xml_root import inspect_xml
from .profile import (
    FRAME,
    LIMIT_AREA,
    LIMIT_VOLUME,
    NUMBER,
    PROFILE,
    ROOT,
    VERSION,
    one,
    q,
    scale,
    text,
    value,
)


def _loops(shell, factor):
    for face in shell:
        if face.tag != q("PolyLoop"):
            raise ValueError("Expected gbXML PolyLoop")
        points = []
        for point in face:
            if (
                point.tag != q("CartesianPoint")
                or len(point) != 3
                or any(n.tag != q("Coordinate") for n in point)
            ):
                raise ValueError("Expected three gbXML coordinates per point")
            points.append(tuple(value(n, factor) for n in point))
        yield points


def _quantity(root, room, label, dimension, tagged):
    node = one(room, label, required=tagged)
    if node is None:
        return None
    unit = node.get("unit", root.get(label.lower() + "Unit"))
    result = value(node, scale(unit, dimension))
    if result <= 0:
        raise ValueError("Expected positive gbXML " + label)
    return result


def _read_room(root, room, tagged):
    sid = room.get("id")
    if not sid:
        raise ValueError("Missing gbXML Space id")
    geometry = one(room, "ShellGeometry", required=True)
    shell = one(geometry, "ClosedShell", required=True)
    factor = scale(geometry.get("unit", root.get("lengthUnit")), 1)
    measurement = measure_shell(list(_loops(shell, factor)))
    uid = sid
    number = None
    if tagged:
        uid = text(room, "CADObjectId", required=True)
        note = text(room, "Description")
        if note is not None:
            if not note.startswith(NUMBER):
                raise ValueError("Unrecognized gbXML room number")
            number = note[len(NUMBER) :]
    area = _quantity(root, room, "Area", 2, tagged)
    volume = _quantity(root, room, "Volume", 3, tagged)
    discrepancies = []
    if area is not None and abs(area - measurement.footprint.area) > LIMIT_AREA:
        discrepancies.append("area")
    if volume is not None and abs(volume - measurement.volume) > LIMIT_VOLUME:
        discrepancies.append("volume")
    if tagged and (discrepancies or measurement.height is None):
        raise ValueError("Changed gbXML area, volume or ceiling geometry: " + sid)
    result = Space(
        uid=uid,
        number=number,
        name=text(room, "Name"),
        loops_m=measurement.loops(),
        height_m=measurement.height,
        area_m2=measurement.footprint.area,
    )
    native = dict(
        space_id=sid,
        shell_id=geometry.get("id"),
        faces=len(shell),
        length_scale_m=factor,
        cad_ids=[node.text for node in room.findall(q("CADObjectId"))],
        declared_area_m2=area,
        declared_volume_m3=volume,
        measured_area_m2=result.area_m2,
        measured_volume_m3=measurement.volume,
        quantity_discrepancies=discrepancies,
        ceilings=[dict(elevation_m=z, area_m2=a) for z, a in measurement.ceilings],
    )
    return result, native


def read(source, *, frame, host):
    root = inspect_xml(source)
    if root.tag != ROOT:
        raise ValueError("Expected a gbXML document in the standard namespace")
    tagged = root.get("id") == PROFILE
    campus = one(root, "Campus", required=True)
    if tagged and (root.get("version") != VERSION or text(campus, "Description") != FRAME + frame):
        raise ValueError("Unexpected gbXML profile or coordinate frame")
    rooms = campus.findall(q("Building") + "/" + q("Space"))
    if not rooms or len(rooms) != len(list(root.iter(q("Space")))):
        raise ValueError("Expected gbXML spaces inside the campus buildings")
    spaces, native, seen = [], {}, set()
    for room in rooms:
        try:
            space, row = _read_room(root, room, tagged)
        except ValueError as exc:
            raise ValueError(f"gbXML space {room.get('id')}: {exc}") from exc
        ids = {row["space_id"], row["shell_id"]}
        if space.uid in native or not all(ids) or len(ids) != 2 or ids & seen:
            raise ValueError("Duplicate gbXML room reference")
        spaces.append(space)
        seen.update(ids)
        native[space.uid] = row
    if tagged:
        building = one(campus, "Building", required=True)
        area = _quantity(root, building, "Area", 2, True)
        if abs(area - sum(s.area_m2 for s in spaces)) > LIMIT_AREA:
            raise ValueError("Building area differs from the sum of exported rooms")
    stepped = sum(s.height_m is None for s in spaces)
    conflicts = sum(bool(row["quantity_discrepancies"]) for row in native.values())
    limits = [
        "Room shells only. Surfaces, openings, thermal adjacency, construction, loads, schedules and HVAC systems are outside this projection."
    ]
    if stepped:
        limits.append(
            f"{stepped} stepped ceilings. Retain the native file for the full shell. The common model only carries these footprints. See measured volumes and elevations in native evidence."
        )
    if conflicts:
        limits.append(
            f"{conflicts} rooms have different declared and measured quantities. Review native evidence before reuse."
        )
    evidence = dict(
        source_sha256=file_hash(source),
        version=root.get("version"),
        stepped_ceilings=stepped,
        quantity_conflicts=conflicts,
        limits=dict(area_m2=LIMIT_AREA, volume_m3=LIMIT_VOLUME),
        exchange_profile=PROFILE if tagged else None,
        simulation_executed=False,
        design_accepted=False,
    )
    return Observation(Model(frame=frame, elements=(), spaces=tuple(spaces)), evidence, native, tuple(limits))
