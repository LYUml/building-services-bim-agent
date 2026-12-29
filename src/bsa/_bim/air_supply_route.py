"""Audit an ordered native supply change across levels at physical port resolution."""

import math
from .air_checks import finite
from .air_design_paths import DUCTS, FITTINGS
from .air_floor_duties import index, supply, TERMINAL


def dot(a, b):
    return math.fsum(x * y for x, y in zip(a, b, strict=True))


def axes(port):
    basis = port.get("axes", [])
    if (
        len(basis) != 3
        or any(len(axis) != 3 or not all(map(finite, axis)) for axis in basis)
        or any(
            abs(dot(u, v) - int(i == j)) > 1e-6
            for i, u in enumerate(basis)
            for j, v in enumerate(basis)
        )
    ):
        raise ValueError("Missing or invalid connector axes")
    return basis


def match_faces(p, other, alignment, rim_limit=None):
    """Return True only for a verified interchange of the local width and height axes."""
    a, b = axes(p), axes(other)
    sizes = p["size_mm"], other["size_mm"]
    positions = p["xyz_mm"], other["xyz_mm"]
    if (
        p["shape"] != other["shape"]
        or p["shape"] not in ("Round", "Rectangular", "Oval")
        or any(len(v) != 3 or not all(map(finite, v)) for v in positions)
        or math.dist(*positions) > alignment
        or any(
            len(row) != (1 if p["shape"] == "Round" else 2)
            or any(not finite(x) or x <= 0 for x in row)
            for row in sizes
        )
    ):
        raise ValueError("Incompatible port centres, normals or section type")
    x, y = sizes
    swap = False
    if len(x) == 2:
        swap = abs(dot(a[0], b[1])) >= 1 - 1e-7
        if any(abs(dot(a[i], b[1 - i if swap else i])) < 1 - 1e-7 for i in (0, 1)):
            raise ValueError("Misaligned noncircular port axes")
    if any(abs(m - n) > 0.001 for m, n in zip(x, y[::-1] if swap else y, strict=True)):
        raise ValueError("Incompatible physical sections")
    error = None
    if dot(a[2], b[2]) > -1 + 1e-7:
        if p["shape"] != "Round" or rim_limit is None or dot(a[2], b[2]) >= 0:
            raise ValueError("Port normals are not opposed")
        # Rotating one circular face onto the other sweeps a chord at the rim.
        # The chord, centre offset and radius difference bound the mismatch.
        chord = math.dist(a[2], [-u for u in b[2]]) * max(x[0], y[0]) / 2
        error = math.dist(*positions) + chord + abs(x[0] - y[0]) / 2
        if error > rim_limit:
            raise ValueError("Circular rim mismatch exceeds the work order")
    return swap, error


def pair(rows, key, p, alignment, tolerance, rim_limit):
    if not p["connected"] or len(p["peers"]) != 1:
        raise ValueError(f"Open or ambiguous physical port at {key}, {p['id']}")
    k, j = p["peers"][0]
    other = rows.get(k)
    q = next((r for r in other["ports"] if r["id"] == j), None) if other else None
    if not q or k == key or not q["connected"] or q["peers"] != [[key, p["id"]]]:
        raise ValueError(f"Missing reciprocal reference to {k}, {j}")
    supply(q, "Out" if p["direction"] == "In" else "In", k)
    if (
        not finite(q["flow_l_s"])
        or q["flow_l_s"] < 0
        or abs(q["flow_l_s"] - p["flow_l_s"]) > tolerance
    ):
        raise ValueError(f"Peer airflow mismatch at {k}, {j}")
    try:
        swap, offset = match_faces(p, q, alignment, rim_limit)
    except ValueError as exc:
        raise ValueError(f"{exc} at {key}, {p['id']} and {k}, {j}") from exc
    return k, j, swap, offset


def passages(order):
    gate = order["handoff"]
    spec = order["supply_path"]
    if "existing_round_rim_mm" in spec:
        limit = spec["existing_round_rim_mm"]
        if (
            not finite(limit)
            or not 0 < limit <= min(0.5, order["position_tolerance_mm"])
            or not isinstance(spec.get("rim_basis"), str)
            or not spec["rim_basis"].strip()
        ):
            raise ValueError(
                "Specify a sourced rim tolerance within the position tolerance"
            )
    source = order["supply_path"]["equipment"]
    if (
        not source.get("uid")
        or type(source.get("port")) is not int
        or source["port"] < 0
    ):
        raise ValueError("Supply path requires an equipment identity and outlet port")
    specs = [
        dict(uid=gate["uid"], inlet=gate.get("inlet"), outlet=gate["port"]),
        *order["supply_path"]["passages"],
    ]
    pairs = {s["uid"]: (s["inlet"], s["outlet"]) for s in specs}
    if len(pairs) != len(specs) or any(
        a == b or any(type(x) is not int or x < 0 for x in (a, b))
        for a, b in pairs.values()
    ):
        raise ValueError("Declare distinct accessory passages")
    return pairs


def observe(order, context, route, *, baseline=False):
    """Follow the single incoming supply at each component. Check all outlets of tees."""
    rows = index(context)
    spec = order["supply_path"]["equipment"]
    target = spec["uid"], spec["port"]
    tol = order["flow_tolerance_l_s"]
    alignment = min(order["position_tolerance_mm"], 0.5)
    allowed = passages(order)
    limit = order["supply_path"].get("existing_round_rim_mm")
    walk = []
    visited = set()
    key = route[0]
    outgoing = None
    while True:
        if key in visited:
            raise ValueError(f"Supply loop at {key}")
        visited.add(key)
        item = rows[key]
        uid, kind = item["uid"], item["category"]
        source = kind == "OST_MechanicalEquipment"
        ports = {p["id"]: p for p in item["ports"]}
        if source:
            if (uid, outgoing) != target:
                raise ValueError(f"Wrong equipment outlet at {key}, {outgoing}")
            ports = {outgoing: ports[outgoing]}
        elif outgoing is None:
            if kind != TERMINAL or uid != order["terminal"]["uid"] or len(ports) != 1:
                raise ValueError("Unexpected supply terminal")
        elif kind == "OST_DuctAccessory":
            if (
                uid not in allowed
                or len(ports) != 2
                or allowed.pop(uid)
                != (next((j for j in ports if j != outgoing), None), outgoing)
            ):
                raise ValueError(f"Undeclared supply passage at {key}")
        elif not (
            (kind in DUCTS and len(ports) == 2)
            or (
                kind == "OST_DuctFitting"
                and item.get("part_type") in (FITTINGS | {"Pants"})
                and len(ports) >= 2
            )
        ):
            raise ValueError(f"Unverified through connection at {key}")
        incoming = [j for j, p in ports.items() if p["direction"] == "In"]
        if len(incoming) != int(not source) or outgoing in incoming:
            raise ValueError(f"Ambiguous flow direction at {key}")
        inlet = None if source else incoming[0]
        weights = {}
        mates = {}
        turned = False
        residuals = {}
        for j, p in ports.items():
            supply(p, "In" if j == inlet else "Out", key)
            value = p["flow_l_s"]
            if (
                not finite(value)
                or value < 0
                or (not baseline and j in (inlet, outgoing) and value == 0)
            ):
                raise ValueError(f"Invalid flow at {key}, {j}")
            k, end, swap, offset = pair(rows, key, p, alignment, tol, limit)
            if offset is not None:
                residuals[j] = offset
            weights[j] = value
            mates[j] = (k, end, rows[k]["uid"])
            if j == inlet:
                turned = swap
        if not source and outgoing is not None:
            residual = weights[inlet] - math.fsum(
                v for j, v in weights.items() if j != inlet
            )
            if abs(residual) > tol:
                raise ValueError(f"Supply flow imbalance at {key}")
        if kind in DUCTS or kind == TERMINAL:
            q = item["flow_l_s"]
            if (
                not finite(q)
                or q < 0
                or (not baseline and q == 0)
                or abs(q - weights[inlet]) > tol
            ):
                raise ValueError(f"Parameter and physical port duty differ at {key}")
        walk.append(
            dict(
                member=key,
                uid=uid,
                category=kind,
                type_id=item["type_id"],
                inlet=inlet,
                outlet=outgoing,
                interchanged_axes=turned,
                sections={j: (p["shape"], p["size_mm"]) for j, p in ports.items()},
                peers=mates,
                flows=weights,
                existing_rim_mm=residuals,
            )
        )
        if source:
            break
        key, outgoing, _ = mates[inlet]
    if allowed or [e["member"] for e in walk[: len(route)]] != route:
        raise ValueError("Unused passage or wrong supply path")
    return walk


def compare(order, before, after, route, target):
    old = observe(order, before, route, baseline=True)
    new = observe(order, after, route)
    first = new[0]
    tol = order["flow_tolerance_l_s"]
    delta = target - old[0]["flows"][old[0]["inlet"]]
    if abs(first["flows"][first["inlet"]] - target) > tol:
        raise ValueError("Wrong terminal port duty")
    for a, b in zip(old, new, strict=True):
        if any(a[k] != b[k] for k in a if k not in {"flows", "existing_rim_mm"}):
            raise ValueError(f"Supply path or section changed at {a['member']}")
        for port, error in b["existing_rim_mm"].items():
            prior = a["existing_rim_mm"].get(port)
            if prior is None or error > prior + 0.001:
                raise ValueError(
                    f"New or increased rim mismatch at {b['member']}, {port}"
                )
        for j, v in b["flows"].items():
            change = delta if j in (b["inlet"], b["outlet"]) else 0
            if abs(v - a["flows"][j] - change) > tol:
                raise ValueError(
                    f"Unexpected supply redistribution at {b['member']}, {j}"
                )
    source = new[-1]
    last = source["outlet"]
    summary = dict(
        status="pass",
        equipment=source["member"],
        outlet=last,
        before_l_s=old[-1]["flows"][last],
        after_l_s=source["flows"][last],
        ducts=sum(e["category"] in DUCTS for e in new),
        junctions=sum(len(e["flows"]) > 2 for e in new),
        connections=len(new) - 1,
        interchanged_axes=sum(e["interchanged_axes"] for e in new),
    )
    inclined = {
        tuple(sorted(((e["member"], j), e["peers"][j][:2]))): error
        for e in new
        for j, error in e["existing_rim_mm"].items()
    }
    if inclined:
        summary.update(
            inclined_joints=len(inclined),
            max_rim_mm=max(inclined.values()),
            rim_limit_mm=order["supply_path"]["existing_round_rim_mm"],
            rim_basis=order["supply_path"]["rim_basis"],
        )
    return dict(
        summary=summary,
        path=new,
        prior_system=before.get("system"),
        system=after.get("system"),
    )
