"""Stage a complete schedule on a physically incomplete model, without issuing it."""

from collections import defaultdict

from . import air_duties, air_tables, continuity, joint_check


TABLE = "BSA terminal airflow"


def need_table(capture, rows):
    visible = {
        r["mark"]
        for t in capture.get("air_tables", [])
        if t["role"] == "DuctTerminal"
        and "flow" in t.get("columns", {})
        and "unavailable" not in t
        for r in t["rows"]
    }
    missing = rows.keys() - visible
    if missing and any(v["name"] == TABLE for v in capture["views"]):
        raise ValueError(
            "Preserve existing schedule. Review missing native terminal rows."
        )
    return bool(missing)


def expected_inventory(before, after, table_id):
    if table_id is None:
        return before
    table = next((t for t in after["air_tables"] if t["id"] == table_id), None)
    if (
        not table
        or table["name"] != TABLE
        or table["role"] != "DuctTerminal"
        or table.get("columns") != {"mark": 0, "flow": 2}
        or "unavailable" in table
        or any(v["id"] == table_id or v["name"] == TABLE for v in before["views"])
    ):
        raise ValueError("Unexpected terminal schedule after staging")
    return dict(
        before,
        views=before["views"] + [dict(id=table_id, kind="Schedule", name=TABLE)],
        air_tables=before["air_tables"] + [dict(table, rows=[])],
    )


def controls(data):
    options = data.get("stage_controls", {})
    if "stage_controls" not in data:
        return (), ()
    if (
        not isinstance(options, dict)
        or set(options) != {"basis", "passive_transfers", "calculate_from_terminals"}
        or not air_duties._name(options["basis"])
    ):
        raise ValueError("Document the equipment correction and passive transfer scope")
    passive = options["passive_transfers"]
    calculate = options["calculate_from_terminals"]
    if (
        any(
            not isinstance(v, list) or not all(air_duties._name(k) for k in v)
            for v in (passive, calculate)
        )
        or not passive + calculate
        or len(set(passive + calculate)) != len(passive + calculate)
    ):
        raise ValueError("Declare unique equipment and passive transfer marks")
    return passive, calculate


def scope(capture, rows, passive=(), calculate=()):
    items, _, pins, terminals = air_duties.inventory(
        capture, rows, allow_split=True, passive=passive, calculate=calculate
    )
    by_owner = defaultdict(list)
    graph = defaultdict(set)
    opened = set()
    for key, p in pins.items():
        by_owner[key[0]].append(key)
        if not p.get("system_type_id") or not p.get("system_type"):
            raise ValueError("Missing service type on " + str(items[key[0]]["mark"]))
        if not p["physically_connected"] and not p["references"]:
            opened.add(key)
            continue
        target = dict(
            ports=[p],
            type_id=p["system_type_id"],
            classification=p["classification"],
            system_type=p["system_type"],
        )
        graph[key].add(joint_check.face(key, pins, target))
    for uid, keys in by_owner.items():
        if items[uid]["role"] not in continuity.AIR_PASSAGES:
            continue
        if (
            len({(pins[k]["classification"], pins[k]["system_type_id"]) for k in keys})
            != 1
        ):
            raise ValueError("Mixed air types on " + str(items[uid]["mark"]))
        for k in keys[1:]:
            graph[k].add(keys[0])
            graph[keys[0]].add(k)
    units = {
        e["mark"]: uid for uid, e in items.items() if e["role"] == "MechanicalEquipment"
    }
    intended = {}
    instances = []
    totals = defaultdict(float)
    for mark, uid in terminals.items():
        t = rows[mark]
        cls, normal = air_duties.SERVICES[t["service"]]
        (key,) = by_owner[uid]
        p = pins[key]
        roots = [
            k
            for k in by_owner.get(units.get(t["equipment"]), [])
            if pins[k]["classification"] == cls
            and pins[k]["assigned_direction"] == air_duties.OPPOSITE[normal]
            and pins[k]["system_type_id"] == p["system_type_id"]
        ]
        if (
            len(roots) != 1
            or p["classification"] != cls
            or p["assigned_direction"] != normal
        ):
            raise ValueError("Ambiguous equipment or conflicting service at " + mark)
        intended[key] = roots[0]
        totals[roots[0]] += t["flow_lps"]
        instances.append(dict(uid=uid, flow_lps=t["flow_lps"]))

    if set(passive) - {e["mark"] for e in items.values()}:
        raise ValueError("Unknown passive transfer")
    equipment = []
    for mark in calculate:
        uid = units.get(mark)
        if not by_owner.get(uid) or items[uid]["pinned"] or items[uid]["grouped"]:
            raise ValueError("Missing or protected equipment " + mark)
        quantities = []
        for k in sorted(by_owner[uid]):
            p = pins[k]
            if k not in totals or not air_duties._matches(
                p["assigned_flow_m3h"], totals[k]
            ):
                raise ValueError(
                    "Terminal sum differs from equipment preset at " + mark
                )
            quantities.append(
                dict(
                    port=k[1], assigned_m3h=p["assigned_flow_m3h"], target_lps=totals[k]
                )
            )
        equipment.append(dict(mark=mark, uid=uid, ports=quantities))

    def location(k):
        return dict(mark=items[k[0]]["mark"], port=k[1], xyz_m=pins[k]["origin_m"])

    missing = set(pins)
    components = []
    claimed_systems = set()
    targets = defaultdict(float)
    while missing:
        first = min(missing)
        pending = [first]
        part = set()
        while pending:
            k = pending.pop()
            if k not in part:
                part.add(k)
                pending.extend(graph[k] - part)
        missing -= part
        leaves = part & intended.keys()
        actual = {k for k in part if items[k[0]]["role"] == "MechanicalEquipment"}
        expected = {intended[k] for k in leaves}
        boundaries = part & opened
        if len(expected | actual) > 1:
            raise ValueError("Crossed equipment paths near " + str(location(first)))
        if not boundaries and (not actual or not leaves):
            raise ValueError("Isolated closed network near " + str(location(first)))
        systems = sorted({pins[k]["system_id"] for k in part})
        if claimed_systems.intersection(systems):
            raise ValueError("Logical system spans disconnected physical networks")
        claimed_systems.update(systems)
        verified = False
        if not boundaries:
            # A split numbered network can be physically intact. Require the same
            # tree and terminal coverage as a normal issue, then flag its IDs.
            amounts = defaultdict(float)
            air_duties._circuit(items, pins, sorted(part), rows, amounts, {}, {})
            verified = len(systems) == 1
            if verified:
                targets.update(amounts)
        components.append(
            dict(
                ports=len(part),
                systems=systems,
                terminals=sorted(items[k[0]]["mark"] for k in leaves),
                actual=[location(k) for k in actual],
                intended=[location(k) for k in expected],
                open_ports=[location(k) for k in sorted(boundaries)],
                closed_tree_one_system=verified,
            )
        )
    return dict(
        components=components,
        instances=instances,
        targets=dict(targets),
        equipment=equipment,
        passive=list(passive),
    )


def _changes(before, after, planned, observed):
    """Permit only complete in-tree consolidation onto a surviving named system."""
    was, now = planned["components"], observed["components"]
    merge = {}
    for a, b in zip(was, now, strict=True):
        if a == b:
            continue
        if (
            len(a["systems"]) <= 1
            or len(b["systems"]) != 1
            or b["systems"][0] not in a["systems"]
            or any(
                a[k] != b[k] for k in a.keys() - {"systems", "closed_tree_one_system"}
            )
        ):
            raise ValueError("Reopened physical components differ from the original")
        merge.update(
            {sid: b["systems"][0] for sid in a["systems"] if sid != b["systems"][0]}
        )
    owners, views = air_duties._frozen_inventory(before)
    names = {
        p["system_id"]: p["system"]
        for e in before["elements"]
        for p in e["connectors"]
        if p["domain"] == continuity.AIR
    }
    count = 0
    for _, ports in owners.values():
        for p in ports.values():
            if p["domain"] == continuity.AIR and p["system_id"] in merge:
                p["system_id"] = merge[p["system_id"]]
                p["system"] = names[p["system_id"]]
                count += 1
    if (owners, views) != air_duties._frozen_inventory(after):
        raise ValueError(
            "Inventory, port settings, service geometry or connections changed"
        )
    return dict(
        mapping=[dict(previous=k, current=v) for k, v in sorted(merge.items())],
        ports=count,
    )


def verify(before, after, rows, planned, *, new_table=None):
    before = expected_inventory(before, after, new_table)
    observed = scope(after, rows, passive=planned["passive"])
    consolidation = _changes(before, after, planned, observed)
    old = {
        e["mark"]: e["connectors"][0]
        for e in before["elements"]
        if e["role"] == "DuctTerminal" and e["mark"] in rows
    }
    new = {
        e["mark"]: e
        for e in after["elements"]
        if e["role"] == "DuctTerminal" and e["mark"] in rows
    }
    directions = {
        (new[m]["unique_id"], e["connectors"][0]["id"]): air_duties.SERVICES[
            rows[m]["service"]
        ][1]
        for m, e in new.items()
    }
    graph = continuity.inspect(after["elements"], terminal_directions=directions)
    targets = {
        (e["unique_id"], e["connectors"][0]["id"]): rows[m]["flow_lps"]
        for m, e in new.items()
    }
    schedules = air_tables.compare_tables(before, after, targets, [])
    if new_table is not None and schedules["unverified_terminal_rows"]:
        raise ValueError("Incomplete new terminal airflow schedule")
    traced = {p["terminal"]["mark"]: p["equipment"]["mark"] for p in graph["paths"]}
    owners, ports = joint_check.index(after)
    edited = {e["uid"] for e in planned["equipment"]}
    for e in before["elements"]:
        if e["role"] == "DuctTerminal" or e["unique_id"] in edited:
            continue
        for p in e["connectors"]:
            q = ports[e["unique_id"], p["id"]]
            if p["domain"] == continuity.AIR and any(
                p.get(n) != q.get(n)
                for n in ("flow_configuration", "assigned_flow_m3h")
            ):
                raise ValueError("Unexpected air control change at " + str(e["mark"]))
    closed = observed["targets"]
    errors = []
    for k, q in sorted(closed.items()):
        p = ports[k]
        e = owners[k[0]]
        if (
            not air_duties._matches(p["flow_m3h"], q)
            or p["direction"] not in ("In", "Out")
            or p["assigned_direction"] in ("In", "Out")
            and p["assigned_direction"] != p["direction"]
            or e["role"] in ("DuctCurves", "FlexDuctCurves")
            and not air_duties._matches(e.get("flow_m3h"), q)
        ):
            errors.append(
                dict(
                    mark=e["mark"],
                    element=e["id"],
                    port=k[1],
                    target_lps=q,
                    live_m3h=p["flow_m3h"],
                    direction=p["direction"],
                )
            )
    evidence = []
    for mark, row in sorted(rows.items()):
        p = new[mark]["connectors"][0]
        q = row["flow_lps"]
        if p["flow_configuration"] != "Preset" or not air_duties._matches(
            p["assigned_flow_m3h"], q
        ):
            raise ValueError("Failed to reopen prescribed terminal duty at " + mark)
        if mark in traced and traced[mark] != row["equipment"]:
            raise ValueError("Wrong live equipment at " + mark)
        evidence.append(
            dict(
                mark=mark,
                element=new[mark]["id"],
                target_lps=q,
                assigned_m3h=p["assigned_flow_m3h"],
                before_m3h=old[mark]["flow_m3h"],
                live_m3h=p["flow_m3h"],
                equipment=row["equipment"],
                traced=mark in traced,
                closed_tree=(new[mark]["unique_id"], p["id"]) in closed,
                live_match=air_duties._matches(p["flow_m3h"], q),
            )
        )
    return dict(
        consolidation=consolidation,
        schedules=schedules,
        passive_transfers_unverified=planned["passive"],
        calculated_equipment=planned["equipment"],
        closed_ports=len(closed),
        closed_disagreements=errors,
        terminals=evidence,
        components=observed["components"],
        paths=graph["paths"],
        faults=graph["faults"],
        pending=graph["pending"],
    )
