"""Convert one directed supply tree to measured segments and reopen every trial IFC."""

from dataclasses import replace
from math import dist, isclose

from .. import observed_air, readback
from ..model_adapters import Host, ifc, read_model
from ..readback.comparison import compare
from ..readback.primitives import straight
from ..readback.topology import Index
from .policy import identifier, keys, number


def read(source, brief):
    observed_air.check_brief(brief)
    if len(brief["branches"]) != 1 or brief["passages"]:
        raise ValueError("Use a single supply tree without equipment passages")
    adapter = {".json": "exchange", ".ifc": "ifc"}.get(source.suffix.lower())
    if not adapter:
        raise ValueError("Expected a model exchange JSON or IFC")
    return read_model(adapter, source, frame=brief["frame"]).model


def tree(model, brief):
    """Collapse fittings to nodes. Each straight duct must join two distinct nodes."""
    branch = brief["branches"][0]
    targets = branch["terminal_duties_l_s"]
    if observed_air.review(model, brief)["status"] != "pass":
        raise ValueError("Model duties, connections or geometry do not pass the independent air brief")
    index = Index(model)
    if len(index.neighbour) != len(index.ports):
        raise ValueError("Every supply port needs exactly one reciprocal peer")
    systems, heights, segments, terminals, sources = set(), [], {}, {}, []
    for e in model.elements:
        for p in e.ports:
            if (p.origin_m is None or p.shape != "round" or not p.size_m or
                    p.service != "supply_air" or p.direction not in ("in", "out")):
                raise ValueError("Expected placed round supply ports with flow direction")
            systems.add(identifier(p.system, "supply system"))
            heights.append(p.origin_m[2])
            peer = index.neighbour[e.uid, p.id]
            if (index.ports[peer].direction == p.direction
                    or index.ports[peer].size_m != p.size_m
                    or (e.role == "duct") == (index.elements[peer[0]].role == "duct")):
                raise ValueError("Expected opposite and equal duct-to-node port sections")
        ins = [p for p in e.ports if p.direction == "in"]
        outs = [p for p in e.ports if p.direction == "out"]
        if e.role == "equipment" and not ins and len(outs) == 1:
            sources.append(e.uid)
            keys(branch["supply"], ("mark", "port"), "Supply")
            if branch["supply"] != dict(mark=e.mark, port=outs[0].id):
                raise ValueError("Different supply equipment")
        elif e.role == "terminal" and len(ins) == 1 and not outs and e.mark in targets:
            terminals[e.uid] = number(targets[e.mark], "design L/s", positive=True)
        elif e.role == "fitting" and len(ins) == 1 and outs:
            continue
        elif e.role == "duct" and len(ins) == len(outs) == 1 and straight(e):
            if ins[0].size_m != outs[0].size_m:
                raise ValueError("Constant duct bore required")
            segments[e.uid] = {
                "id": e.uid, "from": index.neighbour[e.uid, ins[0].id][0],
                "to": index.neighbour[e.uid, outs[0].id][0],
                "length_m": dist(*e.axis_m), "diameter_m": ins[0].size_m[0],
            }
        else:
            raise ValueError(f"Unsupported supply element or direction: {e.uid}")
    if (len(sources) != 1 or len(systems) != 1 or not segments or
            len(terminals) != len(targets) or max(heights) - min(heights) > 1e-7):
        raise ValueError("One level, complete supply tree required")
    return sources[0], terminals, segments


def resize(model, diameters):
    """Preserve port identities, centres, directions, flows, rooms and graph."""
    def revised(e, p):
        uid = e.uid if e.role == "duct" else p.peers[0][0]
        return replace(p, size_m=(diameters[uid],))

    elements = tuple(replace(e, ports=tuple(revised(e, p) for p in e.ports)) for e in model.elements)
    return replace(model, elements=elements)


def reopen(model, folder, *, verify):
    path = folder / "model.ifc"
    if not verify:
        folder.mkdir(parents=True, exist_ok=False)
        ifc.write(model, path, host=Host())
        readback.write(model, folder / "model.json")
    saved = readback.read(folder / "model.json")
    if compare(model, saved)["status"] != "preserved":
        raise ValueError("Saved exchange differs from proposed design")
    observed = ifc.read(path, frame=model.frame, host=Host())
    comparison = compare(model, observed.model, precision=ifc.PRECISION)
    if comparison["status"] != "preserved":
        raise ValueError(f"IFC differs from design: {comparison['differences'][:2]}")
    count = observed.evidence["swept_envelopes_checked"]
    if count != sum(e.role == "duct" for e in model.elements):
        raise ValueError("Every optimized duct needs a verified IFC swept body")
    return observed.model, count


def check_flows(model, result, tolerance):
    """Also check intermediate flow readings, not just the terminal sum."""
    flow = {s["id"]: s["flow_m3_s"] * 1000 for s in result["segments"]}
    for e in model.elements:
        for p in e.ports:
            uid = e.uid if e.role == "duct" else p.peers[0][0]
            if p.flow_l_s is None or not isclose(p.flow_l_s, flow[uid], abs_tol=tolerance, rel_tol=0):
                raise ValueError(f"Port duty disagrees with network: {e.uid}/{p.id}")
        if e.role == "duct" and e.flow_l_s is not None and not isclose(
                e.flow_l_s, flow[e.uid], abs_tol=tolerance, rel_tol=0):
            raise ValueError(f"Duct duty disagrees with network: {e.uid}")
