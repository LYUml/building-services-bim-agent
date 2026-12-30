"""Convert one directed supply tree to measured segments and reopen every trial IFC."""

from dataclasses import replace

from .. import observed_air, readback
from ..model_adapters import Host, ifc, read_model
from ..readback.comparison import compare
from ..supply_tree import check_flows, tree

__all__ = ["read", "tree", "resize", "reopen", "check_flows"]


def read(source, brief):
    observed_air.check_brief(brief)
    if len(brief["branches"]) != 1 or brief["passages"]:
        raise ValueError("Use a single supply tree without equipment passages")
    adapter = {".json": "exchange", ".ifc": "ifc"}.get(source.suffix.lower())
    if not adapter:
        raise ValueError("Expected a model exchange JSON or IFC")
    return read_model(adapter, source, frame=brief["frame"]).model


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
