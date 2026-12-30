"""Reopen the selected IFC and measure geometry before accepting any recalculation."""

from collections import Counter
from dataclasses import replace
from math import dist, isclose

from bsa import observed_air, readback, supply_tree
from bsa.model_adapters import Host, ifc
from bsa.readback.codec import dump_json, load_json
from bsa.readback.comparison import compare
from bsa.readback.topology import Index
from . import properties, solids
from .projection import combined, SERVICES


def _measure(model, schedule):
    index = Index(model)
    if len(index.neighbour) != len(index.ports):
        raise ValueError("Every distribution port needs exactly one reciprocal peer")
    for a, b in index.pairs():
        x, y = index.ports[a], index.ports[b]
        if (x.service != y.service or x.system != y.system or x.direction == y.direction
                or x.flow_l_s != y.flow_l_s or dist(x.origin_m, y.origin_m) > 1e-7
                or dist(x.size_m, y.size_m) > 1e-7 or dist(x.normal, tuple(-n for n in y.normal)) > 1e-7):
            raise ValueError(f"Unexpected connection or duty at {a} and {b}")
    measured = {name: {} for name in SERVICES}
    roles = {"duct": "air", "pipe": "water", "cable": "power"}
    for uid, spec in schedule.items():
        e = index.elements[uid]
        p, q = e.ports
        name = roles[e.role]
        if p.service != spec["DutyService"] or q.service != p.service:
            raise ValueError("Unexpected service for " + uid)
        length = dist(*e.axis_m)
        d, = p.size_m
        outer = e.outer_diameter_m if e.outer_diameter_m is not None else d
        if (not isclose(d, q.size_m[0], abs_tol=1e-8) or not isclose(length, e.length_m, abs_tol=1e-8)
                or not isclose(outer, spec["OuterDiameter_m"], abs_tol=1e-8)
                or outer > spec["ReservedDiameter_m"] + 1e-8):
            raise ValueError("Unproved section, axis or outside reserve " + uid)
        if name == "air":
            measured[name][uid] = dict(length_m=length, diameter_m=d)
        else:
            measured[name][uid] = (d, length)
    return measured, dict(ports=len(index.ports), joints=len(index.neighbour) // 2,
                          roles=dict(Counter(e.role for e in model.elements)))


def reopen(groups, lights, folder, *, verify=False):
    model, duty, schedule = combined(groups, lights)
    native = folder / "combined.ifc"
    portable = folder / "combined.json"
    reference = folder / "sections.json"
    if not verify:
        folder.mkdir(parents=True, exist_ok=False)
        properties.write(model, schedule, native)
        readback.write(model, portable)
        dump_json(reference, schedule)
    if compare(model, readback.read(portable))["status"] != "preserved" or load_json(reference) != schedule:
        raise ValueError("Portable design or design section schedule differs")
    observation = ifc.read(native, frame=model.frame, host=Host())
    saved = observation.model
    comparison = compare(model, saved, precision=ifc.PRECISION)
    if comparison["status"] != "preserved":
        raise ValueError(f'Saved services differ from the proposed design {comparison["differences"][:2]}')
    checked = observation.evidence["swept_envelopes_checked"]
    if checked != len(model.elements):
        raise ValueError("Every routed service and light requires an explicit verified body")
    membership = properties.audit(native, observation, schedule)
    geometry = solids.read(native, observation, schedule, groups["air"][0].site["to_model"])
    measured, counts = _measure(saved, schedule)
    air = replace(saved, elements=tuple(e for e in saved.elements if e.ports and e.ports[0].service == "supply_air"))
    review = observed_air.review(air, duty)
    if review["status"] != "pass":
        raise ValueError("Combined IFC failed independent supply duties and geometry")
    for tree, case in zip(groups["air"][1], groups["air"][2], strict=True):
        subset = replace(air, elements=tuple(e for e in air.elements if e.ports[0].system == tree["source"]))
        supply_tree.check_flows(subset, case["design"]["network_at_budget"], 1e-6)
    return measured, saved, dict(evidence=observation.evidence, frame=model.frame, comparison=comparison,
                                 counts=counts, references=len(saved.architecture), membership=membership,
                                 geometry=geometry,
                                 air=review, accepted_for_construction=False)
