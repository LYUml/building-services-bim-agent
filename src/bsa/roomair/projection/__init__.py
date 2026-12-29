"""Map verified room plans to a host-independent model, keeping the measured room polygons."""

from dataclasses import dataclass
from math import isclose

from bsa.field import spaces
from bsa.readback import Model, Space

from .. import circuits, survey
from . import air, building


@dataclass(frozen=True)
class Storey:
    source_id: str
    model: Model
    duties: dict
    rooms: tuple[dict, ...]
    rows: tuple[dict, ...]


def _room(r):
    from shapely import orient_polygons

    shape = orient_polygons(spaces.polygon(r))
    if not isclose(r["net_area_m2"], shape.area, abs_tol=1e-7):
        raise ValueError("Source room area changed during projection")
    return Space(
        uid=r["id"],
        number=r["key"],
        name=r["kind"].replace("_", " ").title(),
        loops_m=tuple(
            tuple((x, y, r["z"]) for x, y in list(loop.coords)[:-1])
            for loop in (shape.exterior, *shape.interiors)
        ),
        height_m=r["h"],
        area_m2=shape.area,
    )


def storeys(model, brief, plan, *, frame):
    levels = survey.prepare(model, brief)
    rooms = survey.flatten(levels)
    rows = plan["rooms"]
    for room, t in zip(rooms, rows, strict=True):
        if (room["key"], room["id"]) != (t["key"], t["room"]):
            raise ValueError("Candidate room and source identifiers or order differ")
    by_id = {t["room"]: t for t in rows}
    if len(by_id) != len(rows):
        raise ValueError("Duplicate room identifier")
    nodes, ducts = circuits.layout(rooms, rows, brief)
    floor_elements = spaces.parse(model)
    for level in levels:
        if not level["rooms"]:
            continue
        active = tuple(level["rooms"])
        duties = tuple(by_id[r["id"]] for r in active)
        result = Model(
            frame=frame,
            spaces=tuple(_room(r) for r in active),
            architecture=tuple(building.parts(floor_elements[level["id"]])),
            elements=tuple(e for t in duties for e in air.circuit(t, nodes, ducts)),
        )
        yield Storey(level["id"], result, air.duties(frame, duties), active, duties)
