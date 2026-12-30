"""Match routed rooms and references against the original survey, in building axes."""

from copy import deepcopy
from dataclasses import dataclass
from math import isclose
from types import MappingProxyType

from bsa.field import spaces
from bsa.readback.footprints import polygon
from bsa.routing_site.brief import Brief
from bsa.routing_site.geometry import Part
from bsa.routing_site.occupied import align, profile

from ..projection.building import CONTEXT

MATCH_M = 1e-6


def _check(expected, shape, z, height):
    if (
        abs(expected.z - z) > MATCH_M
        or not height
        or abs(expected.h - height) > MATCH_M
        or expected.p.boundary.hausdorff_distance(shape.boundary) > MATCH_M
        or expected.p.symmetric_difference(shape).area > expected.p.length * MATCH_M
    ):
        raise ValueError("Survey footprint or elevation differs for " + expected.id)


def _part(row):
    kind = "DOOR" if row["kind"] == "ENTRANCE_DOOR" else row["kind"]
    return Part(row["id"], kind, row["p"], row["z"], row["h"])


@dataclass(frozen=True)
class Scope:
    inputs: Brief
    rooms: dict
    duties: dict
    references: dict
    crossings: tuple

    def check_references(self, supply):
        if supply.glazing or {s.uid for s in supply.spaces} != self.rooms.keys():
            raise ValueError("Expected the complete supply room and transit scope")
        for s in supply.spaces:
            shape, _ = polygon(s)
            _check(self.rooms[s.uid], shape, s.loops_m[0][0][2], s.height_m)
        by_source = {p.source_uid: p for p in supply.architecture}
        if by_source.keys() != self.references.keys() or len(by_source) != len(supply.architecture):
            raise ValueError("Supply architecture must identify each uncut survey reference once")
        for key, p in by_source.items():
            ref = self.references[key]
            if p.kind != CONTEXT[ref.kind]:
                raise ValueError("Unexpected supply reference type for " + key)
            _check(ref, polygon(p)[0], p.loops_m[0][0][2], p.height_m)


def check_plan(storeys, brief, rank):
    """Reject a stale thermal selection without repeating the placement optimization."""
    from .. import thermal_loads

    for level in storeys:
        for room, row in zip(level.rooms, level.rows, strict=True):
            loads = thermal_loads.duty(room, brief)
            if len(row["skipped_eligible"]) != rank or any(
                not isclose(loads[k], row[k], rel_tol=1.0e-10, abs_tol=1.0e-7)
                for k in ("sensible_w", "latent_w", "heating_w", "cooling_w")
            ):
                raise ValueError("Equipment plan does not belong to these design duties: " + room["key"])


def measure(model, site, floor):
    """Cache the common source observations, independent of the selected supply network."""
    b = Brief.read(deepcopy(site["brief"]))
    axes = align(site, floor.model)
    survey = spaces.parse(model)[floor.source_id]
    home = spaces.homes(survey)[b.model["unit"]]
    rooms = {
        p["id"]: _part(p) for p in home if p["kind"] in b.duties or p["kind"] in b.service["transit_kinds"]
    }
    rows = site["rooms"] + site["transit_rooms"]
    if (
        len(rows) != len(rooms)
        or {p["id"] for p in rows} != rooms.keys()
        or {r["id"] for r in site["rooms"]} != {k for k, p in rooms.items() if p.kind in b.duties}
    ):
        raise ValueError("Unexpected survey room scope")
    duties = {}
    for row in rows:
        source = rooms[row["id"]]
        ref = profile(row)
        q = b.flow(source) if source.kind in b.duties else 0.0
        if (
            source.kind != ref.kind
            or not isclose(q, row["flow_l_s"], abs_tol=1e-8)
            or abs(source.z + b.layer["above_floor_m"] - site["z_m"]) > MATCH_M
        ):
            raise ValueError("Inconsistent supply layer or room duty")
        _check(axes.local(source), ref.p, ref.z, ref.h)
        if q:
            duties[source.id] = q
    if any(site[k] != b.layer[k] for k in ("clearance_m", "max_outer_diameter_m")):
        raise ValueError("Supply reservation differs from routing brief")
    refs = {r["id"]: _part(r) for r in survey if r["kind"] in CONTEXT or r["kind"] == "ENTRANCE_DOOR"}
    if {(p.source_uid, p.kind) for p in floor.model.architecture} != {
        (k, CONTEXT[p.kind]) for k, p in refs.items()
    }:
        raise ValueError("Storey has unrepresented architectural references")
    from .penetrations import permitted

    return Scope(
        b,
        MappingProxyType(rooms),
        MappingProxyType(duties),
        MappingProxyType(refs),
        tuple(permitted(site, axes, refs)),
    )
