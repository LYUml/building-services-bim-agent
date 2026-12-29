"""Compile terminal duties through actual, reciprocal Revit air trees.

A calculated circuit with no preset can be directionless. First trace without
live flow. After native regeneration require the directed evidence as well.
"""

from collections import Counter, defaultdict
from math import fsum, isfinite
from sys import float_info

from bsa.port_paths.index import PortRoutes
from . import continuity

# Service at the terminal, relative to its connector. An external discharge
# grille is downstream of a fan, unlike a room extract grille.
SERVICES = {
    "supply": ("SupplyAir", "In"),
    "return": ("ReturnAir", "Out"),
    "extract": ("ExhaustAir", "Out"),
    "intake": ("OtherAir", "Out"),
    "discharge": ("ExhaustAir", "In"),
}
OPPOSITE = {"In": "Out", "Out": "In"}


def _name(value):
    return isinstance(value, str) and value and value == value.strip()


def _positive(q):
    return type(q) in (float, int) and 0 < q < float_info.max / 3.6


def _resolve(rows):
    """Only follow declared design links across the same equipment boundary."""
    sources = {
        "return": "supply",
        "extract": "supply",
        "intake": "supply",
        "discharge": "extract",
    }
    used = set()
    for service, expected in sources.items():
        for mark, t in rows.items():
            if t["service"] != service or "sum_of" not in t:
                continue
            members = t["sum_of"]
            if not isinstance(members, list) or not members:
                raise ValueError(f"{mark} needs explicit terminal marks")
            values = []
            for key in members:
                linked = rows.get(key) if _name(key) else None
                if (
                    not linked
                    or (service, key) in used
                    or linked["equipment"] != t["equipment"]
                    or linked["service"] != expected
                ):
                    raise ValueError(
                        f"{mark} has a duplicate, missing or incompatible {expected} dependency"
                    )
                used.add((service, key))
                values.append(linked["flow_lps"])
            try:
                t["flow_lps"] = fsum(values)
            except OverflowError as exc:
                raise ValueError(f"{mark} invalid total flow") from exc
            if not _positive(t["flow_lps"]):
                raise ValueError(f"{mark} invalid total flow")
    return rows


def schedule(data, digest):
    if (
        not isinstance(data, dict)
        or set(data) - {"design_comments", "pressure", "condensate"}
        != {"schema", "model_sha256", "basis", "terminals"}
        or data["schema"] != "bsa.air-duties/1"
        or data["model_sha256"] != digest
        or not _name(data["basis"])
        or not isinstance(data["terminals"], list)
        or not data["terminals"]
    ):
        raise ValueError("Supply the design basis, terminal duties and exact RVT hash")
    bindings = data.get("design_comments", [])
    if (
        not isinstance(bindings, list)
        or not all(_name(k) for k in bindings)
        or len(bindings) != len(set(bindings))
    ):
        raise ValueError("Provide unique marks for explicitly linked design comments")
    rows = {}
    for t in data["terminals"]:
        base = {"mark", "equipment", "service"}
        if not isinstance(t, dict) or set(t) not in (
            base | {"flow_lps"},
            base | {"sum_of"},
        ):
            raise ValueError(
                "Expected mark, equipment, service and either flow_lps or sum_of"
            )
        mark, service = t["mark"], t["service"]
        if (
            not _name(mark)
            or not _name(t["equipment"])
            or mark in rows
            or not _name(service)
            or service not in SERVICES
            or ("flow_lps" in t and not _positive(t["flow_lps"]))
            or ("sum_of" in t and service == "supply")
        ):
            raise ValueError(
                "Need unique marks, named equipment, known services and positive finite L/s"
            )
        rows[mark] = dict(t)
    return _resolve(rows)


def _circuit(items, ports, keys, duties, target, directions, routes):
    """Each component is a single physical tree with one equipment port."""
    system = ports[keys[0]]["system"]
    graph, sides, sources, leaves = defaultdict(list), {}, [], []
    members = set(keys)
    for k in keys:
        uid = k[0]
        other = continuity.reciprocal(k, ports)
        if other is None or other not in members:
            raise ValueError(
                f"{system} / {items[uid]['mark']} / port {k[1]} needs one reciprocal joint on this system"
            )
        p, q = ports[k], ports[other]
        dims = {
            "Round": ("diameter_mm",),
            "Rectangular": ("height_mm", "width_mm"),
        }.get(p["shape"])
        if (
            not dims
            or p["shape"] != q["shape"]
            or any(
                not p.get(d)
                or not q.get(d)
                or min(p[d], q[d]) <= 0
                or abs(p[d] - q[d]) > 0.01
                for d in dims
            )
        ):
            raise ValueError(
                f"{system} / {items[uid]['mark']} / port {k[1]} joint size or profile conflict"
            )
        if (uid, other[0]) in sides:
            raise ValueError(f"{system} has parallel runs")
        sides[uid, other[0]] = k
        graph[uid].append(other[0])
        if items[uid]["role"] == "MechanicalEquipment":
            sources.append(k)
        if items[uid]["role"] == "DuctTerminal":
            leaves.append(k)
    if len(sources) != 1 or not leaves or len(keys) != 2 * (len(graph) - 1):
        raise ValueError(f"{system} needs a terminal tree with one equipment port")
    root = sources[0]
    equipment = items[root[0]]["mark"]
    paths = PortRoutes(graph, root[0])
    if len(paths) != len(graph):
        raise ValueError(f"{system} has disconnected components")
    for k in leaves:
        mark = items[k[0]]["mark"]
        t = duties[mark]
        kind, direction = SERVICES[t["service"]]
        if (
            equipment != t["equipment"]
            or ports[k].get("assigned_direction") != direction
            or ports[root].get("assigned_direction") != OPPOSITE[direction]
            or ports[k]["classification"] != kind
        ):
            raise ValueError(
                f"{mark} / {system} / actual equipment {equipment} or port service conflicts with design"
            )
        directions[k] = direction
        path = paths[k[0]]
        routes[mark] = [sides[a, b] for a, b in zip(path, path[1:])] + [k]
        for a, b in zip(path, path[1:]):
            target[sides[a, b]] += t["flow_lps"]
            target[sides[b, a]] += t["flow_lps"]
    if any(k not in target or not isfinite(target[k] * 3.6) for k in keys):
        raise ValueError(f"{system} has unserved or invalid branches")


def inventory(capture, duties, *, allow_split=False, passive=(), calculate=()):
    elements = capture["elements"]
    items = {e["unique_id"]: e for e in elements}
    if (
        capture["link_instances"]
        or len(items) != len(elements)
        or len({e["id"] for e in elements}) != len(items)
    ):
        raise ValueError("Need a standalone inventory with unique native identities")
    marks = Counter(e["mark"] for e in elements)
    systems, ports, terminals = defaultdict(list), {}, {}
    for uid, e in items.items():
        mark, role = e["mark"], e["role"]
        air = [p for p in e["connectors"] if p["domain"] == continuity.AIR]
        if mark in passive:
            if role != "DuctTerminal" or e["connectors"] or marks[mark] != 1:
                raise ValueError(
                    "Passive transfer must have no service connectors " + str(mark)
                )
            continue
        if role == "DuctTerminal":
            if (
                len(air) != 1
                or len(e["connectors"]) != 1
                or e["pinned"]
                or e["grouped"]
                or air[0].get("flow_configuration") not in ("Calculated", "Preset")
            ):
                raise ValueError(f"{mark} needs one editable air port")
            terminals[mark] = uid
        elif role in continuity.AIR_PASSAGES:
            if (
                len(air) < 2
                or (role != "DuctFitting" and len(air) != 2)
                or not allow_split
                and len({p.get("system_id") for p in air}) != 1
            ):
                raise ValueError(f"{mark} has an ambiguous internal passage")
        elif role == "MechanicalEquipment":
            expected = "Preset" if mark in calculate else "Calculated"
            if any(p.get("flow_configuration") != expected for p in air):
                if mark in calculate:
                    raise ValueError(f"{mark} needs unambiguous equipment presets")
                raise ValueError(f"{mark} needs calculated equipment ports")
        elif air:
            raise ValueError(f"{mark} has an unknown air function")
        if (
            air
            and role in ("DuctTerminal", "MechanicalEquipment")
            and (not _name(mark) or marks[mark] != 1)
        ):
            raise ValueError(f"{mark} is not an unambiguous terminal or equipment mark")
        for p in air:
            key = uid, p["id"]
            system = p.get("system_id")
            if (
                key in ports
                or type(system) is not int
                or system <= 0
                or not p.get("system")
                or not p.get("classification")
            ):
                raise ValueError(
                    f"{mark} needs distinct ports on named, classified air systems"
                )
            ports[key] = p
            systems[system].append(key)
    if set(terminals) != set(duties):
        raise ValueError(
            "Cover all terminals exactly once. Check "
            + str(sorted(set(terminals) ^ set(duties)))
        )
    return items, systems, ports, terminals


def plan(capture, duties):
    """Refuse partial edits, unsupported families, ambiguous marks and hidden branches."""
    items, systems, ports, terminals = inventory(capture, duties)
    target, directions, routes = defaultdict(float), {}, {}
    for keys in systems.values():
        if len({(ports[k]["system"], ports[k]["classification"]) for k in keys}) != 1:
            raise ValueError("Inconsistent system name or classification")
        _circuit(items, ports, keys, duties, target, directions, routes)
    return dict(
        routes=routes,
        ports=ports,
        targets=dict(target),
        directions=directions,
        systems=len(systems),
        instances=[
            dict(uid=uid, flow_lps=duties[m]["flow_lps"])
            for m, uid in terminals.items()
        ],
    )


def _frozen_inventory(capture, edits=(), *, drains=None):
    """Conserve captured identities, geometry, joint refs, views and non-air evidence."""
    state = {}
    updates = {item["uid"]: item for item in edits}
    permitted = drains["ports"] if drains else set()
    for e in capture["elements"]:
        fields = dict(e)
        if e["unique_id"] in updates:
            edit = updates[e["unique_id"]]
            if fields.get("comment") != edit["before"]:
                raise ValueError("Stale comment source")
            fields["comment"] = edit["after"]
        fields.pop("displayed_flow", None)
        connectors = fields.pop("connectors")
        if e["role"] in ("DuctCurves", "FlexDuctCurves") or (
            e["role"] == "PipeCurves"
            and connectors
            and all((e["unique_id"], p["id"]) in permitted for p in connectors)
        ):
            fields.pop("flow_m3h", None)
        ports = {}
        for p in connectors:
            kept = dict(p)
            if p["domain"] == continuity.AIR:
                for name in (
                    "direction",
                    "flow_m3h",
                    "assigned_flow_m3h",
                    "flow_configuration",
                ):
                    kept.pop(name, None)
            elif (e["unique_id"], p["id"]) in permitted:
                kept.pop("flow_m3h", None)
                if (e["unique_id"], p["id"]) in drains["sources"]:
                    kept.pop("assigned_flow_m3h", None)
                    kept.pop("flow_configuration", None)
            ports[p["id"]] = kept
        state[e["unique_id"]] = fields, ports
    views = [v for v in capture["views"] if not drains or v != drains["new_view"]]
    return state, sorted(views, key=lambda x: x["id"])


def _matches(v, q):
    return (
        type(v) in (float, int)
        and v > 0
        and abs(v - q * 3.6) <= continuity.DUTY_TOLERANCE
    )


def equipment_balances(rows):
    """Compare scheduled port volumes. Keep fan-only or incomplete boundaries open."""
    by_unit = defaultdict(lambda: defaultdict(float))
    for t in rows.values():
        by_unit[t["equipment"]][t["service"]] += t["flow_lps"]
    checks = []
    for mark, flows in sorted(by_unit.items()):
        inlet = sum(q for service, q in flows.items() if SERVICES[service][1] == "Out")
        outlet = sum(q for service, q in flows.items() if SERVICES[service][1] == "In")
        status = "unverified"
        if inlet and outlet:
            status = (
                "balanced"
                if abs(inlet - outlet) * 3.6 <= continuity.DUTY_TOLERANCE
                else "review"
            )
        checks.append(
            dict(
                mark=mark,
                services_lps=dict(flows),
                inlet_lps=inlet,
                outlet_lps=outlet,
                residual_lps=inlet - outlet,
                status=status,
            )
        )
    return checks


def audit(before, after, duties, *, edits=(), drains=None):
    old = plan(before, duties)
    new = plan(after, duties)
    if (
        _frozen_inventory(before, edits, drains=drains)
        != _frozen_inventory(after, drains=drains)
        or old["targets"] != new["targets"]
    ):
        raise ValueError(
            "Native inventory, views, service geometry or connections changed"
        )

    def warnings(c):
        return Counter(
            (r["message"], tuple(r["ids"]), tuple(r.get("reference_ids", [])))
            for r in c["warnings"]
        )

    if warnings(after) - warnings(before):
        raise ValueError("Additional Revit warnings after regeneration")
    items = {e["unique_id"]: e for e in after["elements"]}
    graph = continuity.inspect(after["elements"], terminal_directions=new["directions"])
    problems, readings, hold = [], [], []
    circuits = {items[k[0]]["id"] for k in new["ports"]}
    for reason in graph["faults"] + graph["pending"]:
        (problems if reason["element"] in circuits else hold).append(reason)
    for path in graph["paths"]:
        mark = path["terminal"]["mark"]
        if path["equipment"]["mark"] != duties[mark]["equipment"]:
            problems.append(
                dict(mark=mark, reason="Directed path reaches different equipment")
            )
    if len(graph["paths"]) != len(duties) or len(graph["totals"]) != new["systems"]:
        problems.append(
            dict(reason="Incomplete directed terminal or equipment coverage")
        )
    for k, q in sorted(new["targets"].items()):
        e = items[k[0]]
        previous, p = old["ports"][k], new["ports"][k]
        value = p.get("flow_m3h")
        reason = []
        if not _matches(value, q):
            reason.append("port duty")
        if (
            p.get("assigned_direction") in ("In", "Out")
            and p["assigned_direction"] != p["direction"]
        ):
            reason.append("flow direction")
        if k in new["directions"] and (
            p.get("flow_configuration") != "Preset"
            or not _matches(p.get("assigned_flow_m3h"), q)
        ):
            reason.append("terminal preset")
        if e["role"] in ("DuctCurves", "FlexDuctCurves") and not _matches(
            e.get("flow_m3h"), q
        ):
            reason.append("duct parameter")
        row = dict(
            mark=e["mark"],
            element=e["id"],
            port=k[1],
            role=e["role"],
            system=p["system"],
            target_lps=q,
            before_m3h=previous.get("flow_m3h"),
            after_m3h=value,
            before_assigned_m3h=previous.get("assigned_flow_m3h"),
            after_assigned_m3h=p.get("assigned_flow_m3h"),
            before_configuration=previous.get("flow_configuration"),
            after_configuration=p.get("flow_configuration"),
            delta_lps=value / 3.6 - q if value is not None else None,
        )
        readings.append(row)
        if reason:
            problems.append(dict(**row, reason=", ".join(reason)))
    return dict(
        ports=readings,
        problems=problems,
        other_findings=hold,
        paths=graph["paths"],
        totals=graph["totals"],
        duty_tolerance_m3h=continuity.DUTY_TOLERANCE,
    )
