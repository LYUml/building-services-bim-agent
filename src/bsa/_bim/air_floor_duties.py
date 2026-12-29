"""Read back terminal duty changes along a directed native supply path on a storey."""

import math
from .air_checks import finite
from .air_design_paths import DUCTS, FITTINGS

TERMINAL = "OST_DuctTerminal"
SCHEDULED = DUCTS | {TERMINAL}


def index(frame):
    owners = {}
    uids = set()
    for e in frame["elements"]:
        key = e["id"]
        if (
            key in owners
            or e["uid"] in uids
            or len({p["id"] for p in e["ports"]}) != len(e["ports"])
        ):
            raise ValueError(f"Duplicate native identity at {key}")
        owners[key] = e
        uids.add(e["uid"])
    return owners


def supply(port, way, member):
    if port.get("direction") != way or port.get("system_type") != "SupplyAir":
        raise ValueError(f"Expected {way} supply port on {member} at {port['id']}")


def peer(port, current, j, key, tolerance):
    k = current["id"]
    back = next((p for p in current["ports"] if p["id"] == j), None)
    if not back or back["peers"] != [[key, port["id"]]]:
        raise ValueError(f"One-sided native reference to {k}, {j}")
    ends = [p["xyz_mm"] for p in (port, back)]
    if (
        any(len(x) != 3 or not all(map(finite, x)) for x in ends)
        or math.dist(*ends) > tolerance
        or port["shape"] != back["shape"]
        or not port["size_mm"]
        or port["size_mm"] != back["size_mm"]
    ):
        raise ValueError(f"Supply port location or section mismatch on {key} and {k}")
    return back


def trace(owners, target, handoff, tolerance):
    """Stop at the first exterior reference or an undeclared equipment passage."""
    walked = []
    current = owners[target]
    boundary = None
    while True:
        key = current["id"]
        if key in walked:
            raise ValueError(f"Cycle upstream of the supply terminal at {key}")
        walked.append(key)
        ports = current["ports"]
        kind = current["category"]
        if key == target:
            if kind != TERMINAL or len(ports) != 1:
                raise ValueError("Single supply outlet required")
        elif kind == "OST_DuctAccessory" and current["uid"] == handoff["uid"]:
            inlet = handoff.get("inlet")
            if inlet is None:
                boundary = dict(member=key, reason="handoff")
                break
            if (
                len(ports) != 2
                or inlet == handoff["port"]
                or {p["id"] for p in ports} != {inlet, handoff["port"]}
            ):
                raise ValueError(f"Unverified handoff ports on {key}")
            supply(next(p for p in ports if p["id"] == inlet), "In", key)
        elif kind not in DUCTS and not (
            kind == "OST_DuctFitting" and current.get("part_type") in FITTINGS
        ):
            boundary = dict(member=key, reason="no_declared_passage")
            break
        upstream = [p for p in ports if p.get("direction") == "In"]
        if len(upstream) != 1 or (kind in DUCTS and len(ports) != 2):
            raise ValueError(f"Ambiguous upstream supply at {key}")
        port = upstream[0]
        for p in ports:
            supply(p, "In" if p is port else "Out", key)
        if len(port["peers"]) != 1:
            raise ValueError(
                f"Missing or ambiguous physical peer at {key}, {port['id']}"
            )
        k, j = port["peers"][0]
        if k not in owners:
            boundary = dict(
                member=key, port=port["id"], peer=[k, j], reason="outside_observation"
            )
            break
        current = owners[k]
        supply(peer(port, current, j, key, tolerance), "Out", k)
    return walked, boundary


def junctions(owners, path, tol, alignment):
    """Only count duties from connected native sections touching this junction."""
    for key in path:
        e = owners[key]
        if e["category"] != "OST_DuctFitting" or len(e["ports"]) < 3:
            continue
        missing, flows = [], []
        for port in e["ports"]:
            if len(port["peers"]) != 1:
                raise ValueError(
                    f"Open or multiply referenced supply junction at {key}, {port['id']}"
                )
            k, j = port["peers"][0]
            other = owners.get(k)
            if not other:
                missing.append([k, j])
                continue
            back = peer(port, other, j, key, alignment)
            supply(back, "Out" if port["direction"] == "In" else "In", k)
            q = other["flow_l_s"]
            if other["category"] not in SCHEDULED or not finite(q) or q < 0:
                missing.append([k, j])
            else:
                flows.append(dict(member=k, direction=port["direction"], flow_l_s=q))
        residual = (
            None
            if missing
            else math.fsum(
                v["flow_l_s"] if v["direction"] == "In" else -v["flow_l_s"]
                for v in flows
            )
        )
        yield dict(
            member=key,
            missing=missing,
            duties=flows,
            residual_l_s=residual,
            status="pending" if missing else "pass" if abs(residual) <= tol else "fail",
        )


def readback(order, before, after, route, *, revised):
    """Separate preservation of unloaded source members from the ordered change."""
    old, new = map(index, (before, after))
    if old.keys() != new.keys() or any(
        old[k]["uid"] != new[k]["uid"] or old[k]["category"] != new[k]["category"]
        for k in old
    ):
        raise ValueError("Changed identity in native duty readback")
    key = route[0]
    if new[key]["uid"] != order["terminal"]["uid"]:
        raise ValueError("Changed target in native duty readback")
    args = key, order["handoff"], min(0.5, order["position_tolerance_mm"])
    path, boundary = trace(new, *args)
    if path[: len(route)] != route or trace(old, *args) != (path, boundary):
        raise ValueError("The directed supply path changed")
    target = (
        order["change"]["target_l_s"] if revised else order["terminal"]["initial_l_s"]
    )
    tol = order["flow_tolerance_l_s"]
    initial = old[key]["flow_l_s"]
    if not finite(initial) or initial < 0:
        raise ValueError(f"Cannot establish the original supply duty at {key}")
    delta = target - initial
    checks = []
    inherited = []
    faults = []
    count = 0
    for k, e in sorted(new.items()):
        if e["category"] not in SCHEDULED:
            continue
        count += 1
        was, now = old[k]["flow_l_s"], e["flow_l_s"]
        active = k in path
        row = dict(
            member=k,
            uid=e["uid"],
            category=e["category"],
            system=e.get("system"),
            mark=e.get("mark"),
            before_l_s=was,
            observed_l_s=now,
        )
        if not active and was == now and (was is None or (finite(was) and was == 0)):
            inherited.append(dict(row, reason="missing" if was is None else "zero"))
            continue
        if not finite(was) or was < 0 or not finite(now) or now <= 0:
            faults.append(dict(row, reason="missing_or_nonpositive"))
            continue
        expected = (target if k in route else was + delta) if active else was
        if (
            expected <= 0
            or abs(now - expected) > tol
            or (not active and e["category"] == TERMINAL and was != now)
        ):
            faults.append(
                dict(
                    row,
                    expected_l_s=expected,
                    reason="propagation" if active else "unrelated_change",
                )
            )
        elif active:
            checks.append(dict(row, expected_l_s=expected))
    junction_checks = list(junctions(new, path, tol, args[-1]))
    faults.extend(
        dict(member=v["member"], reason="junction_balance")
        for v in junction_checks
        if v["status"] == "fail"
    )
    record = dict(
        junctions=junction_checks,
        schema="bsa.air-floor-duties/1",
        status="fail" if faults else "pass",
        scope="ordered_supply_change",
        whole_system_accepted=False,
        scheduled=count,
        path=path,
        boundary=boundary,
        design_l_s=target,
        delta_l_s=delta,
        flow_tolerance_l_s=tol,
        duties=checks,
        failures=faults,
        unverified_existing=inherited,
    )
    if "supply_path" in order:
        from .air_supply_route import compare

        record["upstream"] = compare(
            order, before["supply_context"], after["supply_context"], route, target
        )
    return record


def preflight(order, frame, route):
    """Check direction and declared supply passages before attempting a native edit."""
    owners = index(frame)
    walk, _ = trace(
        owners, route[0], order["handoff"], min(0.5, order["position_tolerance_mm"])
    )
    if walk[: len(route)] != route:
        raise ValueError("Supply handoff differs from the correction path")
    if "supply_path" in order:
        from .air_supply_route import observe

        observe(order, frame["supply_context"], route, baseline=True)


def summary(data, digest):
    rows = data["unverified_existing"]
    return dict(
        status=data["status"],
        scope=data["scope"],
        sha256=digest,
        whole_system_accepted=False,
        checked_ducts=sum(r["category"] in DUCTS for r in data["duties"]),
        upstream=data.get("upstream", {}).get("summary"),
        junctions_checked=sum(j["status"] == "pass" for j in data["junctions"]),
        junctions_pending=sum(j["status"] == "pending" for j in data["junctions"]),
        boundary=data["boundary"],
        existing_unverified=len(rows),
        existing_zero_ducts=sum(
            r["category"] in DUCTS and r["reason"] == "zero" for r in rows
        ),
        existing_zero_terminals=sum(
            r["category"] == TERMINAL and r["reason"] == "zero" for r in rows
        ),
    )
