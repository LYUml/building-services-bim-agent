"""Screen measured room-air and proposed supply assets in one survey frame."""

from dataclasses import dataclass, field
from functools import cached_property, lru_cache
from math import dist
from types import MappingProxyType
from typing import Callable

from bsa.readback.model import number, point

from ..optimization import choices, zones
from ..projection import Storey, storeys
from . import maintenance
from bsa.readback.air_envelopes import TOL, body
from .delivery import issue
from .distance import index, interferences
from .maintenance import service_access
from .scope import Scope, check_plan, measure

__all__ = ["Occupancy", "occupancy", "interferences", "filter_site", "issue", "service_access"]


@dataclass(frozen=True)
class Occupancy:
    floor: Storey
    brief: dict
    outer: float
    clearance: float
    axis: tuple
    z: float
    scope: Scope
    fixed: dict
    shape: Callable = field(repr=False)
    query: Callable = field(repr=False)

    @cached_property
    def access_index(self):
        return maintenance.index(self)

    @property
    def frame(self):
        return self.floor.model.frame


def occupancy(model_dict, config, candidate, plan, site):
    """Compile once per occupied layout. Supply models must be in the source frame."""
    if site.get("schema") != "bsa.routing-site/1" or site["brief"]["model"]["adapter"] != "swiss":
        raise ValueError("Use the Swiss dwelling site and its matching room-air plan")
    if site["units"] != {"length": "m", "flow": "L/s"}:
        raise ValueError("Room-air coordination requires a supply flow in L/s")
    inputs = site["brief"]["model"]
    scope = site["scope"]
    if inputs["sha256"] != site["model_sha256"] or any(
        scope[key] != model_dict[key] for key in ("site", "building", "source", "credit")
    ):
        raise ValueError("Routing site and room survey differ")
    choices.validate(config)
    brief, rank = choices.resolve(config, candidate)
    rooms = tuple(storeys(model_dict, brief, plan, frame=scope["frame"]))
    zones.validate(config, [r for floor in rooms for r in floor.rooms])
    check_plan(rooms, brief, rank)
    matching = [level for level in rooms if level.source_id == inputs["floor"]]
    if len(matching) != 1:
        raise ValueError("No unique occupied storey")
    floor = matching[0]
    outer = number(site["max_outer_diameter_m"], positive=True)
    clearance = number(site["clearance_m"])
    if clearance < 0:
        raise ValueError("Negative supply clearance")
    axis = point(site["to_model"]["x_axis"])
    if abs(dist(axis, (0.0, 0.0, 0.0)) - 1.0) > TOL or abs(axis[2]) > TOL:
        raise ValueError("Expected a horizontal unit direction")
    z = number(site["z_m"])
    fixed = MappingProxyType({e.uid: body(e) for e in floor.model.elements})

    @lru_cache(maxsize=4096)
    def geometry(item):
        return body(item, outer=outer, axis=axis)

    return Occupancy(
        floor,
        brief,
        outer,
        clearance,
        axis,
        z,
        measure(model_dict, site, floor),
        fixed,
        geometry,
        index(fixed, clearance),
    )


def filter_site(occ, site):
    from bsa.routing_site.occupied import prune

    updated = prune(site, occ.floor.model)
    return updated, updated["occupancy"]
