"""Compile directed round ducts into the same service graph used for Revit issue."""

from collections import defaultdict
from copy import deepcopy

from . import interference, routed_fans, service_topology, wenta
from .air_circuit import (
    circuit as circuit,
    end_loss as end_loss,
    face as face,
    options as options,
    validate_nodes as validate_nodes,
)
from .design_fields import (
    fields as fields,
    identity as identity,
    vector as vector,
)


def size_network(source, excluded=()):
    """Size the hydraulic tree. Geometry approval is required before use."""
    source = deepcopy(source)
    if excluded:
        for request in source["circuits"].values():
            for mark, line in request["ducts"].items():
                if mark in excluded:
                    line["sizes_mm"] = [
                        d
                        for d in line.get("sizes_mm", source["limits"]["sizes_mm"])
                        if d < excluded[mark]
                    ]
    b = source["limits"]
    fields(b, "rho roughness_mm kinematic_viscosity sizes_mm max_velocity_ms max_pa_m")
    for field in b.keys() - {"sizes_mm"}:
        wenta.number(b[field], field, positive=field != "roughness_mm")
    if not isinstance(b["sizes_mm"], list) or not b["sizes_mm"]:
        raise ValueError("Provide permitted round diameters")
    for mm in b["sizes_mm"]:
        wenta.number(mm, "diameter", positive=True)
    nodes = source["nodes"]
    validate_nodes(nodes)
    devices = {k: dict(n, angle=n.get("angle", 0.0)) for k, n in nodes.items()}
    tags = {identity(k) for k in devices}
    if len(tags) != len(nodes) or not source["circuits"]:
        raise ValueError("Repeated device marks or missing circuits")
    ducts = {}
    studies = {}
    owners = defaultdict(list)
    duties = defaultdict(dict)
    frontiers = {} if "fans" in source else None
    for key, cfg in source["circuits"].items():
        if identity(key) in {k.casefold() for k in studies}:
            raise ValueError("Duplicate circuit " + key)
        runs, proof, members = circuit(key, cfg, devices, b, frontiers)
        studies[key] = proof
        for k in members:
            owners[k].append(key)
        for k, d in runs.items():
            if identity(k) in tags:
                raise ValueError("Repeated mark " + k)
            tags.add(k.casefold())
            ducts[k] = d
        unit = duties[cfg["unit"]]
        if cfg["system"] in unit:
            raise ValueError("One tree per equipment service required")
        unit[cfg["system"]] = proof["final"]["q_m3h"]
    for k, v in devices.items():
        if not owners[k] or len(owners[k]) > 1 and v["kind"] != "AHU":
            raise ValueError("Missing or shared circuit at " + k)
    for k, u in duties.items():
        if (
            abs(
                u.get("S", 0)
                + u.get("EA", 0)
                - u.get("E", 0)
                - u.get("X", 0)
                - u.get("OA", 0)
            )
            > 0.01
        ):
            raise ValueError("Unbalanced air at " + k)
        if (
            u.get("OA", 0) > u.get("S", 0) + 0.01
            or u.get("X", 0) > u.get("EA", 0) + 0.01
        ):
            raise ValueError("Check outdoor and exhaust air at " + k)
    plan = dict(
        nodes=devices,
        ducts=ducts,
        pressure=studies,
        unit_m3h=dict(duties),
        label_terminals=True,
    )
    if frontiers is not None:
        routed_fans.apply(source, plan, frontiers)
    if not service_topology.terminal_branches(plan):
        raise ValueError("Missing room terminals")
    service_topology.intended(devices, ducts)
    return plan


def compile_network(source):
    from . import routed_response

    plan = size_network(source)
    interference.planned(plan["ducts"], {})
    return routed_response.evaluate(source, plan)
