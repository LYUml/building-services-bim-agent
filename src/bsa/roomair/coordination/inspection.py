"""Rebuild both occupancies from the reopened file and report every cross-system gap."""

from dataclasses import replace
from math import hypot

from bsa import observed_air
from bsa.readback.air_schedules import crossing_table, gap_table
from bsa.readback.primitives import ensure_writable

from ..projection import audit
from . import penetrations, systems
from bsa.readback.air_envelopes import TOL, body
from .distance import index, interferences


def _schedule(occ, moving, result):
    flagged = {(r["supply"], r["room_air"]): r["reason"] for r in result["pairs"]}
    rows = []
    for e in sorted(moving.elements, key=lambda e: e.uid):
        shape = occ.shape(e)
        for name in sorted(occ.fixed):
            fixed = occ.fixed[name]
            xy = shape.footprint.distance(fixed.footprint)
            dz = max(0.0, -shape.overlap(fixed))
            gap = hypot(xy, dz)
            state = flagged.get((e.uid, name), "clear")
            if (state == "clear") != (max(xy, dz) > TOL and gap >= occ.clearance - TOL):
                raise ValueError("Gap classification differs for " + e.uid + " / " + name)
            rows.append(
                dict(
                    supply=e.uid,
                    room_air=name,
                    plan_gap_m=xy,
                    vertical_gap_m=dz,
                    gap_m=gap,
                    required_m=occ.clearance,
                    status=state,
                )
            )
    if len(rows) != result["checks"] or abs(min(r["gap_m"] for r in rows) - result["minimum_gap_m"]) > TOL:
        raise ValueError("Incomplete measured clearances")
    return gap_table(rows)


def review(occ, source, model, brief):
    topology = ensure_writable(model)
    if len(topology.ports) != len(topology.neighbour):
        raise ValueError("Unpaired port in the combined model")
    recirculation, supply = systems.split(occ, model)
    circuits = audit.check(occ.floor, recirculation, occ.brief)
    measured_brief, served = systems.duties(occ, supply)
    if measured_brief != brief:
        raise ValueError("Reopened supply assignments differ")
    air = observed_air.review(model, brief)
    if air["status"] != "pass":
        raise ValueError("Measured branch connectivity or duty differs: " + str(air["checks"]))
    fixed = {e.uid: body(e) for e in recirculation.elements}
    measured = replace(occ, fixed=fixed, query=index(fixed, occ.clearance))
    expected = interferences(occ, source)
    gaps = interferences(measured, supply)
    if (
        expected["failures"] != gaps["failures"]
        or expected["checks"] != gaps["checks"]
        or abs(expected["minimum_gap_m"] - gaps["minimum_gap_m"]) > TOL
    ):
        raise ValueError("Reopened cross-system separations differ")
    sleeves = penetrations.review(measured, supply)
    schedules = {
        "clearance.csv": _schedule(measured, supply, gaps),
        "sleeves.csv": crossing_table(sleeves),
    }
    counts = dict(
        rooms=len(model.spaces),
        references=len(model.architecture),
        room_circuits=len(circuits["circuits"]),
        room_members=len(fixed),
        supply_members=len(supply.elements),
        sources=len(served["source_rooms"]),
        terminals=len(served["deliveries"]),
        ports=len(topology.ports),
        joints=len(topology.ports) // 2,
        proposed_sleeves=len(sleeves),
    )
    return dict(
        counts=counts,
        room_air=circuits,
        air=air,
        supply=served,
        sleeves=sleeves,
        clearance=gaps,
        failures=circuits["failures"] + gaps["failures"],
    ), schedules
