"""Independent single-storey checks. No file, host or sheet operations."""

import json
from collections import Counter

from bsa.readback.air_schedules import crossing_table, gap_table
from bsa.readback.clearance import building
from bsa.readback.footprints import polygon
from bsa.readback.model import number
from bsa.readback.primitives import ensure_writable

from bsa import observed_air
from bsa.roomair.installation.service import findings, maintenance

from . import circuits, openings, separation
from .model import Level, Scene


def _counts(model, ix, fixed, moving, groups, sources, deliveries, cuts):
    return dict(
        rooms=len(model.spaces),
        references=len(model.architecture),
        room_circuits=len(groups),
        room_members=len(fixed),
        supply_members=len(moving),
        sources=len(sources),
        terminals=len(deliveries),
        ports=len(ix.ports),
        joints=len(ix.ports) // 2,
        proposed_sleeves=len(cuts),
    )


def _bind(model, report, brief):
    existing = report["room_air"]
    if (
        report["schema"] != "bsa.roomair-coordination/1"
        or model.frame != report["frame"]
        or existing["schema"] != "bsa.indoor-circuits/1"
        or existing["frame"] != model.frame
        or existing["floor"] != report["floor"]
        or any(
            report[k] is not False for k in ("design_accepted", "wall_openings_cut", "construction_approved")
        )
        or existing["design_accepted"] is not False
        or existing["architectural_parts"] != dict(Counter(e.kind for e in model.architecture))
        or existing["survey_sources"] != len({e.source_uid for e in model.architecture})
    ):
        raise ValueError("Expected a reviewed, unapproved single-storey issue")
    air = observed_air.review(model, brief)
    if air["status"] != "pass" or json.loads(json.dumps(air, allow_nan=False)) != report["air"]:
        raise ValueError("Airflow, duty or connection evidence differs")
    ix = ensure_writable(model)
    if len(ix.ports) != len(ix.neighbour):
        raise ValueError("Unpaired connection in combined model")
    return ix


def rebuild(model, report, brief, tables):
    """Return only measured geometry and review findings needed for the drawing set."""
    ix = _bind(model, report, brief)
    rooms = {s.uid: s for s in model.spaces}
    profiles = {k: polygon(s, z_tolerance_m=1e-6)[0] for k, s in rooms.items()}
    gaps = report["clearance"]
    outer = number(gaps["max_outer_diameter_m"], positive=True)
    gap = number(gaps["clearance_m"])
    if gap < 0:
        raise ValueError("Negative required gap")
    existing = report["room_air"]
    by_zone, fixed = circuits.recirculation(model, ix, rooms, existing)
    trees, moving, sources, delivered = circuits.supply(
        model, ix, profiles, rooms, report["supply"], fixed, outer
    )
    scene = Scene(tuple(building(p) for p in model.architecture), {**fixed, **moving})
    rows = tuple(separation.measure(moving, fixed, gap))
    failed = separation.check(rows, gaps)
    cuts = openings.verify(model, ix.elements, scene, moving, report["sleeves"], outer, gap)
    if (
        gap_table(rows) != tables["clearance.csv"]
        or crossing_table(report["sleeves"]) != tables["sleeves.csv"]
    ):
        raise ValueError("Coordination schedules differ from observed objects")
    if (
        _counts(model, ix, fixed, moving, by_zone, sources, delivered, cuts) != report["counts"]
        or existing["members"] != len(fixed)
        or existing["ports"] != sum(len(ix.elements[k].ports) for k in fixed)
        or existing["joints"] * 2 != existing["ports"]
        or existing["failures"] + failed != report["failures"]
    ):
        raise ValueError("Inconsistent service group counts or findings")
    access = maintenance(by_zone, ix.elements, profiles, scene)
    holds = tuple(report["failures"] + findings(access)["failures"])
    return Level(
        model,
        report["floor"],
        rooms,
        profiles,
        ix.elements,
        scene,
        by_zone,
        trees,
        delivered,
        sources,
        outer,
        gap,
        rows,
        cuts,
        access,
        holds,
    )
