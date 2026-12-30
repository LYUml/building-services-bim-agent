"""Turn surveyed spaces and a sourced brief into a finite distribution design space."""

import hashlib
import json
from pathlib import Path

from bsa.source_refs import file_hash

from bsa import workspace

from .brief import Brief, canonical

ADAPTERS = ("swiss", "exchange", "ifc", "sketchup", "blender")


def _read(path, settings):
    if settings.get("adapter") not in ADAPTERS:
        raise ValueError("Unknown routing site model adapter")
    if settings["adapter"] == "swiss":
        from . import swiss

        return swiss.read(path, settings)
    from . import models

    return models.read(path, settings)


def build(config: dict, *, model: Path, occupied=None) -> dict:
    from .connections import candidates
    from .geometry import Axes
    from .grid import Layer
    from .reach import assess

    path = Path(model).resolve()
    if not path.is_file() or not workspace.allowed(path):
        raise ValueError("Select a saved building in the project")
    brief = Brief.read(config)
    digest = file_hash(path)
    if digest != brief.model["sha256"]:
        raise ValueError("Building SHA-256 mismatch")
    rooms, obstacles, context = _read(path, brief.model)
    flows = brief.duties
    kinds = flows.keys() | set(brief.service["transit_kinds"])
    if kinds - {room.kind for room in rooms}:
        raise ValueError("Some requested room kinds are missing from the selected building scope")
    obstacles.extend(p for p in rooms if p.kind not in kinds)
    rooms = sorted((p for p in rooms if p.kind in kinds), key=lambda p: p.id)
    axes = Axes.select(rooms, brief)
    rooms = [axes.local(p) for p in rooms]
    obstacles = [axes.local(p) for p in sorted(obstacles, key=lambda p: p.id)]
    if len({p.id for p in rooms + obstacles}) != len(rooms) + len(obstacles):
        raise ValueError("Duplicate room or obstacle identifier")
    for i, room in enumerate(rooms):
        if any(room.p.intersection(other.p).area > 1e-8 for other in rooms[:i]):
            raise ValueError("Route rooms overlap in plan")
    site = Layer(rooms, obstacles, brief)
    nodes, edges = site.graph()
    sources, terminals = candidates(site, nodes, edges)
    key = brief.duty_key
    served = [{**p.row(), key: brief.duty(p)} for p in rooms if p.kind in flows]
    transit = [{**p.row(), key: 0.0} for p in rooms if p.kind not in flows]
    reach, failures = assess(served, edges, sources, terminals, brief.layer["clearance_m"])
    if file_hash(path) != digest:
        raise ValueError("Building changed during readback")
    result = dict(
        schema="bsa.routing-site/1",
        units={"length": "m", "flow": "L/s"} if key == "flow_l_s" else {"length": "m", "electrical": "kW"},
        model_sha256=digest,
        brief_sha256=hashlib.sha256(canonical(config).encode()).hexdigest(),
        brief=config,
        scope=context,
        frame=context["frame"] + ("-routing" if brief.layer["align"] != "model" else ""),
        to_model=axes.mapping(),
        grid_origin_m=site.origin,
        grid_counts=site.counts,
        z_m=site.z,
        reachability=reach,
        failures=failures,
        nodes=nodes,
        edges=edges,
        sources=sources,
        terminals=terminals,
        rooms=served,
        transit_rooms=transit,
        obstacles=[dict(**p.row(), in_layer=p.meets(site.z, brief.radius)) for p in obstacles],
        design_accepted=False,
        **{k: brief.layer[k] for k in ("grid_step_m", "max_outer_diameter_m", "clearance_m")},
    )
    neutral = json.loads(canonical(result))
    if occupied is not None:
        from .occupied import prune

        return prune(neutral, occupied)
    return neutral


def verify(config: dict, *, model: Path, site: dict, occupied=None) -> dict:
    expected = build(config, model=model, occupied=occupied)
    if canonical(site) != canonical(expected):
        raise ValueError("Routing site differs from fresh building measurements and decisions")
    return expected
