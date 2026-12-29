"""File-scoped drawing inventory and bound schedule edits using shipped U-C4N source."""
from dataclasses import asdict
from importlib.metadata import version
import json
import math
from pathlib import Path

import ezdxf
from ezdxf import bbox

from .source_refs import file_hash as digest
from .packaged_source import sources
from .uc4n.entities import _entity_info_dxf, _layer_info_dxf, BlockInfo


COMMIT = "6f6a538255ca9f885232e845ac32f10b4433fe3e"


def methods():
    return {Path(__file__), *sources(Path(__file__).with_name("uc4n"))}


def versions():
    return {name: version(name) for name in ("ezdxf", "numpy")}


def inventory(source):
    doc = ezdxf.readfile(source)
    model = doc.modelspace()
    extents = bbox.extents(model)
    blocks = []
    for block in doc.blocks:
        if block.name.startswith("*"):
            continue
        base = block.block.dxf
        blocks.append(asdict(BlockInfo(
            name=block.name, origin=tuple(base.base_point)[:2],
            attribute_count=sum(e.dxftype() == "ATTDEF" for e in block),
            entity_count=len(block), is_xref=bool(base.get("xref_path", "")),
            description=base.get("description", ""))))
    info = dict(name=Path(source).name, full_path=str(source), saved=True,
                entity_count=len(model), layer_count=len(doc.layers), block_count=len(doc.blocks),
                extents_min=list(extents.extmin)[:2] if extents.has_data else [0, 0],
                extents_max=list(extents.extmax)[:2] if extents.has_data else [0, 0],
                units=ezdxf.units.unit_name(doc.units), version=doc.dxfversion, backend="ezdxf")
    return dict(info=info, layers=[asdict(_layer_info_dxf(v, doc.header["$CLAYER"])) for v in doc.layers],
                blocks=blocks, layouts=dict(layouts=list(doc.layouts.names_in_taborder())),
                entities=[asdict(_entity_info_dxf(e, detail=True)) for e in model])


def inspect(source, baseline, out):
    source_sha, baseline_sha = digest(source), digest(baseline)
    base = json.loads(baseline.read_text(encoding="utf-8"))
    saved = inventory(source)
    def keys(rows):
        return {(r["handle"], r["type"], r["layer"]) for r in rows}
    checks = dict(handles_types_layers_match=keys(saved["entities"]) == keys(base["entities"]),
                  layer_table_match={r["name"] for r in saved["layers"]} == {r["name"] for r in base["layers"]},
                  source_unchanged=digest(source) == source_sha, baseline_unchanged=digest(baseline) == baseline_sha)
    if not all(checks.values()):
        raise ValueError("Saved drawing inventory differs from native export")
    record = dict(**saved, upstream_commit=COMMIT, versions=versions(), source_sha256=source_sha,
                  baseline_sha256=baseline_sha, checks=checks, design_accepted=False)
    out.mkdir(parents=True, exist_ok=False)
    (out / "inventory.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    return record


def write(request):
    source, target = (Path(request[k]) for k in ("source", "target"))
    before = digest(source)
    if before != request["source_sha256"] or source == target or target.suffix.lower() != ".dxf":
        raise ValueError("Expected the original DXF and a fresh schedule target")
    doc = ezdxf.readfile(source)
    model = doc.modelspace()
    seen = set()
    for row in request["edits"]:
        handle = row["handle"]
        e = doc.entitydb.get(handle)
        if handle in seen or e is None or e.dxf.owner != model.layout_key:
            raise ValueError(f"Expected a unique bound model handle: {handle}")
        current = _entity_info_dxf(e)
        if (current.type != "TEXT" or current.properties.get("text") != row["before"]
                or doc.layers.get(current.layer).is_locked()):
            raise ValueError(f"Bound model TEXT differs or is locked: {handle}")
        e.dxf.text = row["text"]
        seen.add(handle)
    if request["arrows"]:
        layer = request["arrow_layer"]
        doc.layers.new(layer, dxfattribs={"color": 7})
        for row in request["arrows"]:
            a, b = row["start"], row["end"]
            if len(a) != 3 or len(b) != 3 or not math.isfinite(math.dist(a, b)) or a == b:
                raise ValueError("Expected finite nonzero flow-arrow segments")
            model.add_line(a, b, dxfattribs={"layer": layer})
    if digest(source) != before:
        raise ValueError("Source changed during schedule writing")
    with target.open("x", encoding=doc.output_encoding, errors="dxfreplace") as stream:
        try:
            doc.write(stream)
        except BaseException:
            stream.close()
            target.unlink()
            raise
    return dict(upstream_commit=COMMIT, versions=versions(), source_unchanged=True,
                target_sha256=digest(target), edited_cells=len(seen),
                arrow_lines=len(request["arrows"]), design_accepted=False)
