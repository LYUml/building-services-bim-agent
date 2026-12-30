"""Save candidate IFC geometry and recover every supply branch from the saved file."""

from dataclasses import replace

from bsa import observed_air, readback
from bsa.model_adapters import Host, ifc
from bsa import supply_tree
from bsa.readback.codec import dump_json, load_json
from bsa.readback.comparison import compare
from bsa.service_routes.geometry import asset
from .project import project


def _measure(saved, brief, trees, results):
    """Read connectivity and dimensions without using the route to infer a missing peer."""
    used, items = set(), []
    for tree, result, branch in zip(trees, results, brief["branches"], strict=True):
        members = tuple(e for e in saved.elements if e.ports and all(p.system == tree["source"] for p in e.ports))
        if used.intersection(e.uid for e in members):
            raise ValueError("A saved distribution element belongs to several systems")
        used.update(e.uid for e in members)
        isolated = replace(saved, elements=members)
        source, terminals, measured = supply_tree.tree(isolated, dict(brief, branches=[branch]))
        if source != tree["source"] or terminals != branch["terminal_duties_l_s"]:
            raise ValueError("Source or room duties changed on native readback")
        if measured.keys() != {s["id"] for s in result["segments"]}:
            raise ValueError("Duct coverage changed on native readback")
        runs = []
        for row, segment in zip(tree["runs"], result["segments"], strict=True):
            item = measured[segment["id"]]
            for end, key in (("a", "from"), ("b", "to")):
                node = row[end]
                if item[key] != asset(node, tree["nodes"][node]):
                    raise ValueError("Unexpected duct-to-node incidence")
            runs.append(dict(row, length_m=item["length_m"]))
        items.append((isolated, dict(tree, runs=runs), measured))
    if used != {e.uid for e in saved.elements}:
        raise ValueError("Unaccounted distribution elements")
    return items


def reopen(grid, trees, results, folder, *, verify=False):
    model, brief = project(grid, trees, results)
    native = folder / "model.ifc"
    portable = folder / "model.json"
    duties = folder / "duties.json"
    if not verify:
        folder.mkdir(parents=True, exist_ok=False)
        ifc.write(model, native, host=Host())
        readback.write(model, portable)
        dump_json(duties, brief)
    if (compare(model, readback.read(portable))["status"] != "preserved" or load_json(duties) != brief):
        raise ValueError("Changed design projection or supply brief")
    observation = ifc.read(native, frame=model.frame, host=Host())
    saved = observation.model
    comparison = compare(model, saved, precision=ifc.PRECISION)
    if comparison["status"] != "preserved":
        raise ValueError(f"IFC differs from design: {comparison['differences'][:2]}")
    count = observation.evidence["swept_envelopes_checked"]
    if count != sum(e.role == "duct" or e.box is not None for e in model.elements):
        raise ValueError("Missing IFC duct or connection envelope")
    review = observed_air.review(saved, brief)
    if review["status"] != "pass":
        raise ValueError(f"Saved model or branch duty failed: {review['checks']}")
    measured = _measure(saved, brief, trees, results)
    info = dict(evidence=observation.evidence, comparison=comparison, air=review, model_frame=model.frame,
                references=len(saved.architecture), limitations=list(observation.limitations),
                inferred_bodies=False, proposed_wall_openings_cut=False, design_accepted=False)
    return measured, info
