"""Read a single native MOOSAS XML/GEO pair or the relocatable room bundle."""

import os
from contextlib import redirect_stdout

from ...readback import Model, Space
from ...readback.codec import load_json
from ...readback.model import number
from ...source_refs import file_hash
from ..base import Observation
from .rooms import AREA_LIMIT, PAIR, PROFILE, artifact, hashes, polygon

LIMITS = (
    "Space projection only. Terminals, distribution ports and MEP duties are outside the XML/GEO room model.",
    "Separate room pairs do not establish interzone topology, openings, constructions, loads or simulation readiness.",
)


def _native(xml):
    """Use only an adjacent GEO. Disable DTDs before the upstream XML reader."""
    from defusedxml.ElementTree import parse

    from ...moosas.model import MoosasModel
    from ...room_recognition import spaces

    geo = artifact(xml.parent, xml.with_suffix(".geo").name)
    before = {p.suffix: file_hash(p) for p in (xml, geo)}
    if parse(xml, forbid_dtd=True).getroot().tag != "model":
        raise ValueError("Expected a MOOSAS model XML and adjacent GEO")
    with open(os.devnull, "w") as sink, redirect_stdout(sink):
        rows = spaces(MoosasModel.load(xml), interior_rings=True)
    if not rows or any(r["is_open"] for r in rows):
        raise ValueError("Expected closed MOOSAS spaces")
    if any(file_hash(p) != before[p.suffix] for p in (xml, geo)):
        raise ValueError("Changed MOOSAS XML or GEO during readback")
    return rows, before


def _ring(coords, z):
    if coords and coords[0] == coords[-1]:
        coords = coords[:-1]
    return tuple((x, y, z) for x, y in coords)


def _space(row, metadata, holes):
    loops = tuple(
        _ring(ring, row["floor_elevation_m"])
        for ring in (row["boundary_vertices"], *row["interior_rings"], *holes)
    )
    result = Space(
        uid=metadata["uid"],
        number=metadata["number"],
        name=metadata["name"],
        height_m=row["height_m"],
        loops_m=loops,
    )
    actual = polygon(result)
    if not holes and abs(row["area_m2"] - actual.area) > AREA_LIMIT:
        raise ValueError("MOOSAS area does not agree with the floor geometry")
    from dataclasses import replace

    return replace(result, area_m2=actual.area)


def _single(source, frame):
    rows, digests = _native(source)
    spaces = tuple(_space(row, dict(uid=row["id"], number=None, name=None), []) for row in rows)
    return Observation(
        Model(frame=frame, elements=(), spaces=spaces),
        dict(files=digests, simulation_executed=False),
        {s.uid: dict(moosas_id=s.uid) for s in spaces},
        LIMITS
        + (
            "A standalone pair contains only its own saved geometry. Use the bundle to retain BSA identity and separately measured shafts.",
        ),
    )


def _entry(root, index, entry):
    from ...storey_rooms import closed_voids

    if (
        not isinstance(entry, dict)
        or set(entry) != {"id", "uid", "number", "name", "holes", "source_area_m2", "files"}
        or type(entry["id"]) is not int
        or entry["id"] != index
        or type(entry["holes"]) is not int
        or entry["holes"] < 0
    ):
        raise ValueError("Invalid MOOSAS room index")
    recorded = entry["source_area_m2"]
    if recorded is not None:
        number(recorded, positive=True)
    if hashes(root, index, entry["holes"]) != entry["files"]:
        raise ValueError("Changed MOOSAS room files")
    prefix = f"rooms/{index}/"
    xml = artifact(root, prefix + PAIR[0])
    rows, _ = _native(xml)
    if len(rows) != 1 or rows[0]["interior_rings"]:
        raise ValueError("Expected one saved outer enclosure per room")
    surface = artifact(root, prefix + "surfaces.geo")
    holes = closed_voids(surface.read_bytes()) if entry["holes"] else []
    if len(holes) != entry["holes"]:
        raise ValueError("Lost MOOSAS shaft boundary")
    space = _space(rows[0], entry, holes)
    if recorded is not None and abs(space.area_m2 - recorded) > AREA_LIMIT:
        raise ValueError("Saved MOOSAS room area differs from source")
    evidence = dict(
        moosas_id=rows[0]["id"],
        folder=prefix,
        files=entry["files"],
        closed_voids=len(holes),
        source_area_m2=recorded,
        area_basis="source" if recorded is not None else "derived_from_geometry",
    )
    return space, evidence


def read(source, *, frame, host):
    if source.suffix.lower() == ".xml":
        return _single(source, frame)
    bundle = load_json(source)
    if (
        not isinstance(bundle, dict)
        or set(bundle) != {"schema", "frame", "rooms"}
        or bundle["schema"] != PROFILE
        or bundle["frame"] != frame
        or not isinstance(bundle["rooms"], list)
    ):
        raise ValueError("Expected a MOOSAS room bundle in the selected frame")
    spaces = []
    native = {}
    for index, entry in enumerate(bundle["rooms"], 1):
        space, evidence = _entry(source.parent, index, entry)
        spaces.append(space)
        native[space.uid] = evidence
    return Observation(
        Model(frame=frame, elements=(), spaces=tuple(spaces)),
        dict(bundle_sha256=file_hash(source), simulation_executed=False),
        native,
        LIMITS
        + (
            "Where a room has voids, MOOSAS reopens its outer shell. BSA restores separately checked closed void walls from surfaces.geo.",
        ),
    )
