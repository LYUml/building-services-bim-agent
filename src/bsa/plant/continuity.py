"""Read physical adjacency and design flow from an independent Revit capture."""

from collections import Counter, defaultdict
from math import dist, isfinite

from bsa.port_paths.index import PortRoutes
from . import condensate, rectangular_faces


AIR = "DomainHvac"
DUTY_TOLERANCE = 0.1  # m3/h, agreement of two readbacks, not a TAB tolerance
JOINT_TOLERANCE = 0.001  # m
AIR_PASSAGES = {"DuctCurves", "FlexDuctCurves", "DuctFitting", "DuctAccessory"}
SERVICES = {"SupplyAir": "In", "ReturnAir": "Out", "ExhaustAir": "Out"}


def _number(v):
    return type(v) in (int, float) and isfinite(v)


def _physical(key, port, peer, ref):
    return (
        port["physically_connected"]
        and ref["api_connected_to"]
        and ref["reciprocal_reference"]
        and ref["domain"] == peer["domain"] == port["domain"]
        and ref["connector_type"] == peer["connector_type"]
        and _number(ref["separation_m"])
        and 0 <= ref["separation_m"] <= JOINT_TOLERANCE
        and dist(port["origin_m"], peer["origin_m"]) <= JOINT_TOLERANCE
        and dist(ref["origin_m"], peer["origin_m"]) <= JOINT_TOLERANCE
        and ref["owner_unique_id"] != key[0]
    )


def _reference(ref):
    return ref["owner_unique_id"], ref["connector_id"]


def reciprocal(key, ports):
    """Return the single verified peer even if live flow direction is unresolved."""
    p = ports[key]
    refs = p["references"]
    if len(refs) != 1:
        return None
    other = _reference(refs[0])
    if other not in ports:
        return None
    peer = ports[other]
    reverse = peer["references"]
    if (
        len(reverse) == 1
        and _reference(reverse[0]) == key
        and _physical(key, p, peer, refs[0])
        and _physical(other, peer, p, reverse[0])
    ):
        return other
    return None


def _flow(p):
    return _number(p.get("flow_m3h")) and p["flow_m3h"] > 0


def _service(p):
    return p.get("classification"), p.get("system")


def inspect(elements, warnings=(), *, terminal_directions=None):
    """Trace only documented air passages. A physically connected pipe has no implied duty."""
    owners = {x["unique_id"]: x for x in elements}
    if len(owners) != len(elements) or len({x["id"] for x in elements}) != len(
        elements
    ):
        raise ValueError("Ambiguous native element identity")
    ports, faults, pending = {}, [], []
    adjacency = defaultdict(set)
    pairs = set()
    sections = Counter()
    transposed = []
    terminal_keys = []
    equipment = set()

    def location(key):
        x = owners[key[0]]
        p = ports[key]
        return dict(element=x["id"], mark=x["mark"], port=key[1], xyz_m=p["origin_m"])

    def note(key, reason, review=False, **details):
        (pending if review else faults).append(
            dict(reason=reason, **location(key), **details)
        )

    for uid, item in owners.items():
        keys = []
        for p in item["connectors"]:
            key = uid, p["id"]
            if key in ports:
                raise ValueError("Ambiguous native port identity")
            ports[key] = p
            if p["domain"] == AIR:
                adjacency[key]
                keys.append(key)
                if not _flow(p):
                    note(
                        key,
                        "missing or nonpositive air duty",
                        not _number(p.get("flow_m3h")),
                        m3h=p.get("flow_m3h"),
                        assigned_m3h=p.get("assigned_flow_m3h"),
                        configuration=p.get("flow_configuration"),
                    )
                if p.get("direction") not in ("In", "Out") or not all(_service(p)):
                    note(key, "incomplete air system or direction", True)
        role = item["role"]
        if not keys:
            if (
                role in AIR_PASSAGES
                or role == "DuctTerminal"
                or (role == "MechanicalEquipment" and not item["connectors"])
            ):
                pending.append(
                    dict(
                        element=item["id"],
                        mark=item["mark"],
                        port=None,
                        xyz_m=item.get("origin_m"),
                        reason="no usable service ports",
                    )
                )
            continue
        if role == "MechanicalEquipment":
            equipment.update(keys)
        elif role == "DuctTerminal":
            terminal_keys.extend(keys)
        elif role in AIR_PASSAGES:
            p = [ports[k] for k in keys]
            unique = {_service(o) for o in p}
            direct = Counter(o.get("direction") for o in p)
            if (
                len(unique) != 1
                or not all(next(iter(unique)))
                or not direct["In"]
                or not direct["Out"]
                or direct["In"] + direct["Out"] != len(keys)
                or min(direct["In"], direct["Out"]) != 1
                or (role == "DuctAccessory" and len(keys) != 2)
            ):
                note(keys[0], "unresolved internal passage", True)
                continue
            if all(_flow(o) for o in p):
                residual = sum(
                    o["flow_m3h"] * (1 if o["direction"] == "In" else -1) for o in p
                )
                if abs(residual) > DUTY_TOLERANCE:
                    note(keys[0], "unbalanced internal air duty", residual_m3h=residual)
            for src in keys:
                if ports[src]["direction"] == "In":
                    adjacency[src].update(
                        t for t in keys if ports[t]["direction"] == "Out"
                    )
        else:
            note(keys[0], "unknown internal passage", True)

    # Keep pipe connectivity separate from assigned flow directions. A bidirectional
    # pipe does not prove drainage, refrigerant pairing or gravity fall.
    for key, p in ports.items():
        refs = p["references"]
        if len(refs) != 1:
            note(key, "open or ambiguous physical joint", references=len(refs))
            continue
        ref = refs[0]
        other = _reference(ref)
        if other not in ports:
            note(key, "neighbour outside inventory", True)
            continue
        peer = ports[other]
        if reciprocal(key, ports) is None:
            note(key, "asymmetric or displaced physical joint", peer=location(other))
            continue
        if key > other:
            continue
        pairs.add((key, other))
        if p["domain"] != AIR:
            continue
        if "Rectangular" in (p.get("shape"), peer.get("shape")):
            alignment = rectangular_faces.compare(p, peer)
            sections[alignment] += 1
            if alignment != "aligned":
                details = dict(
                    peer=location(other),
                    sections_mm=[
                        [v.get("width_mm"), v.get("height_mm")] for v in (p, peer)
                    ],
                    width_axes=[v.get("width_axis") for v in (p, peer)],
                )
                if alignment == "transposed":
                    transposed.append(dict(**location(key), **details))
                else:
                    note(
                        key,
                        "rectangular joint / " + alignment,
                        alignment.startswith("unknown"),
                        **details,
                    )
                    continue
        if _flow(p) and _flow(peer):
            residual = p["flow_m3h"] - peer["flow_m3h"]
            if abs(residual) > DUTY_TOLERANCE:
                note(
                    key,
                    "different air duties at joint",
                    peer=location(other),
                    residual_m3h=residual,
                )
        if (
            _service(p) != _service(peer)
            or not all(_service(p))
            or {p.get("direction"), peer.get("direction")} != {"In", "Out"}
        ):
            note(
                key,
                "unresolved or inconsistent air service at joint",
                True,
                peer=location(other),
            )
            continue
        src, end = (key, other) if p["direction"] == "Out" else (other, key)
        adjacency[src].add(end)

    network = {k: sorted(v) for k, v in adjacency.items()}
    reverse = {k: [] for k in network}
    for k, neighbours in network.items():
        for t in neighbours:
            reverse[t].append(k)
    paths = []
    groups = defaultdict(list)
    for k in sorted(terminal_keys):
        p = ports[k]
        expected = (terminal_directions or {}).get(
            k, SERVICES.get(p.get("classification"))
        )
        if expected not in ("In", "Out") or p.get("direction") != expected:
            note(k, "unresolved air terminal direction", True)
            continue
        graph = reverse if expected == "In" else network
        reach = PortRoutes(graph, k)
        ends = sorted(equipment.intersection(reach))
        if len(ends) != 1:
            note(
                k,
                "no unique equipment port",
                True,
                possible_targets=[location(t) for t in ends],
                stops=[location(t) for t in sorted(reach) if not graph[t]],
            )
            continue
        line = reach[ends[0]]
        # A single reachable piece of equipment does not make a route
        # unique. A second arm may lead to a disconnected end. In a radial
        # system each step toward the equipment must have just one successor.
        divided = [t for t in line[:-1] if len(graph[t]) != 1]
        if divided:
            note(
                k,
                "ambiguous branch toward equipment",
                True,
                branches=[
                    dict(**location(t), choices=[location(c) for c in graph[t]])
                    for t in divided
                ],
            )
            continue
        groups[ends[0]].append(k)
        paths.append(
            dict(
                terminal=location(k),
                service=p["classification"],
                duty_m3h=p.get("flow_m3h"),
                equipment=location(ends[0]),
                steps=[location(t) for t in line],
            )
        )
    totals = []
    for k, members in sorted(groups.items()):
        target = ports[k].get("flow_m3h")
        values = [ports[t].get("flow_m3h") for t in members]
        total = sum(values) if all(_number(v) for v in values) else None
        difference = total - target if total is not None and _number(target) else None
        totals.append(
            dict(
                equipment=location(k),
                terminals=len(values),
                equipment_m3h=target,
                terminal_m3h=total,
                residual_m3h=difference,
            )
        )
        if difference is None or abs(difference) > DUTY_TOLERANCE:
            note(
                k,
                "traced terminals do not reconcile with equipment duty",
                True,
                residual_m3h=difference,
            )
    return dict(
        scope="Captured physical pairs and native air duties to the first equipment port. Internal passage is inferred for same-system ducts, branching fittings and two-port accessories. No equipment identity target, pressure, field airflow or pipe performance is established.",
        joint_tolerance_m=JOINT_TOLERANCE,
        duty_tolerance_m3h=DUTY_TOLERANCE,
        reciprocal_pairs=len(pairs),
        **(
            dict(rectangular_joints=dict(counts=dict(sections), transposed=transposed))
            if sections
            else {}
        ),
        terminal_ports=len(terminal_keys),
        condensate=condensate.inspect(owners, ports, pairs, warnings),
        paths=paths,
        totals=totals,
        faults=faults,
        pending=pending,
    )
