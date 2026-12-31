"""Re-design named local circuits when a changed room load releases their layout."""

from copy import deepcopy
import math

from . import room_layout, room_outdoor, design_fields


CHANGE = "bsa.routed-load-change/1"


def check_order(order):
    design_fields.fields(order, "schema previous_sha256 source loads")
    if (
        order["schema"] != CHANGE
        or not isinstance(order["source"], str)
        or not order["source"].strip()
        or not isinstance(order["loads"], dict)
        or not order["loads"]
    ):
        raise ValueError("Specify the changed room demands and their source")


def revised_brief(prior, order):
    check_order(order)
    spec = deepcopy(prior)
    for k, v in order["loads"].items():
        if k not in spec["loads"] or spec["loads"][k] == v:
            raise ValueError("Unknown or unchanged room load " + k)
        spec["loads"][k] = deepcopy(v)
    spec["source"] = prior["source"] + "\n" + order["source"]
    room_layout.validate(spec, prior["ifc_sha256"])
    return spec


def members(source, unit, issued=None):
    circuits = {k: r for k, r in source["circuits"].items() if r["unit"] == unit}
    if len(circuits) != 2 or {c["system"] for c in circuits.values()} != {"S", "E"}:
        raise ValueError("Expected two independent room circuits at " + unit)
    if issued and "ventilation" in issued:
        for kind, systems in (("intake", {"OA", "S"}), ("extract", {"X", "EA"})):
            side = issued["ventilation"][kind]
            extra = {
                k: r for k, r in source["circuits"].items() if r["unit"] == side["unit"]
            }
            if (
                sorted(extra) != side["circuits"]
                or len(extra) != 2
                or {v["system"] for v in extra.values()} != systems
            ):
                raise ValueError("Changed outdoor service identity " + unit)
            circuits.update(extra)
    ducts = {k: r for c in circuits.values() for k, r in c["ducts"].items()}
    nodes = {n for d in ducts.values() for n in (d["a"], d["b"])}
    return set(circuits), set(ducts), nodes


def reselect(data, previous, order, study):
    """Only replace the released rooms. Preserve earlier changes everywhere else."""
    original, plan, observed = previous
    if "room_layout" not in plan:
        raise ValueError("Load changes require an issued room layout")
    old = plan["room_layout"]
    spec = revised_brief(old["brief"], order)
    rooms, levels = room_layout.profiles(data, spec)
    source = deepcopy(original)
    source["source"] = spec["source"]
    study.update(deepcopy(old))
    study["brief"] = spec
    del study["issued"], study["brief_sha256"]
    from . import service_passage

    study.pop("retained_service_runs", None)
    locks = service_passage.retained(plan, order["loads"])
    if locks:
        study["retained_service_runs"] = locks
    for index, key in service_passage.order(spec, rooms):
        if key not in order["loads"]:
            continue
        tag = old["issued"][key]["unit"]
        names, ducts, nodes = members(source, tag, old["issued"][key])
        if any(observed["items"][mark]["pinned"] for mark in ducts | nodes):
            raise ValueError("Pinned component on released circuit " + tag)
        services = nodes & original.get("services", {}).keys()
        for unit in services:
            targets = {row["target"] for row in original["services"][unit].values()}
            targets.update(
                k for k, r in plan["services"]["pipes"].items() if r["a"] == unit
            )
            if any(observed["services"]["items"][k].get("pinned") for k in targets):
                raise ValueError("Pinned plant component on released circuit " + unit)
        room = rooms[key]
        limit = plan.get("ceiling_reserves", {}).get(key)
        if limit is not None:
            room["ceiling_reserve"] = dict(
                depth_m=room["z"] + room["h"] - limit["underside_m"]
            )
        blocked = service_passage.crossings(plan, key, locks)
        attempts = []
        anchor = None
        if blocked:
            anchor = dict(
                original["nodes"][tag],
                hoods={
                    side["hood"]: original["nodes"][side["hood"]]["xyz"]
                    for k, side in old["issued"][key].get("ventilation", {}).items()
                    if k in room_outdoor.PARTS
                },
            )
        for option in [anchor, None] if anchor else [None]:
            record = study["rooms"][key] = {}
            if blocked:
                audit = record["retention"] = dict(
                    fixed=[s["id"] for s in blocked], attempts=attempts
                )
            try:
                fresh = room_layout.local(
                    spec,
                    room,
                    index,
                    [*levels[room["floor"]], *blocked],
                    record,
                    room_outdoor.hoods(source, nodes),
                    context=service_passage.context(spec, key, rooms, source, study),
                    move=option,
                )
            except ValueError as exc:
                attempts.append(
                    dict(
                        anchored=bool(option),
                        reason=str(exc),
                        holds=record.get("holds", {}),
                    )
                )
                if option:
                    continue
                raise
            if blocked:
                audit["anchored"] = bool(option)
                audit["before_xyz"] = anchor["xyz"]
                audit["after_xyz"] = fresh["nodes"][tag]["xyz"]
            break
        if set(fresh["circuits"]) != names or record["initial"]["unit"] != tag:
            raise ValueError("Room circuit identity changed " + key)
        if set(fresh.get("services", {})) != services:
            raise ValueError("Plant identity changed " + key)
        for unit in services:
            source["services"][unit] = fresh["services"][unit]
        if "fans" in fresh:
            for fan, group in fresh["fans"].items():
                if set(source["fans"][fan]["circuits"]) != set(group["circuits"]):
                    raise ValueError("Room fan identity changed " + key)
                source["fans"][fan] = group
        for field, marks in [("nodes", nodes), ("circuits", names)]:
            for mark in marks:
                del source[field][mark]
            if source[field].keys() & fresh[field].keys():
                raise ValueError("Collision with protected marks")
            source[field].update(fresh[field])
    return source


def stable(mark, left, right):
    """Native IDs can change. Check quantity, rotation and every physical neighbour."""
    for field in ("category", "mark", "selection", "system", "pinned"):
        if left.get(field) != right.get(field):
            raise ValueError("Protected native field " + mark + " / " + field)
    for field, eps in (("q", 0.01), ("m", 1e-5), ("mm", 0.01), ("airflow", 0.01)):
        if field in left or field in right:
            if not abs(left[field] - right[field]) <= eps:
                raise ValueError("Protected native quantity " + mark)
    if "xyz" in left and (
        math.dist(left["xyz"], right["xyz"]) > 1e-5
        or abs(math.remainder(left["rotation"] - right["rotation"], math.tau)) > 1e-5
    ):
        raise ValueError("Protected position " + mark)

    def connections(r):
        return sorted(r["ports"], key=lambda p: sorted(p["owners"]))

    for p, q in zip(connections(left), connections(right), strict=True):
        if not (
            p["connected"]
            and q["connected"]
            and p["direction"] == q["direction"]
            and sorted(p["owners"]) == sorted(q["owners"])
            and math.dist(p["xyz"], q["xyz"]) <= 1e-5
            and abs(p["flow"] - q["flow"]) <= 0.01
            and abs(p["mm"] - q["mm"]) <= 0.01
        ):
            raise ValueError("Protected connection " + mark)
    if left.get("displayed_flow", {}).get("text") != right.get(
        "displayed_flow", {}
    ).get("text"):
        raise ValueError("Protected schedule " + mark)


def snapshot(plan, observed, key):
    study = plan["room_layout"]
    result = study["issued"][key]
    unit = result["unit"]
    task = study["rooms"][key]
    items = observed["items"]
    ducts = {
        mark: dict(
            start=row["start"],
            end=row["end"],
            a=row["a"],
            b=row["b"],
            mm=items[mark]["mm"],
            m=items[mark]["m"],
            m3h=items[mark]["q"],
        )
        for mark, row in plan["ducts"].items()
        if plan["pressure"][row["circuit"]]["final"]["root"] == unit
    }
    devices = {
        mark: dict(
            xyz=items[mark]["xyz"],
            selection=items[mark]["selection"],
            kind=plan["nodes"][mark]["kind"],
            flow_m3h=items[mark].get("airflow"),
        )
        for mark in sorted({n for r in ducts.values() for n in (r["a"], r["b"])})
    }
    return dict(
        load_w=task["load_w"],
        required_w=task["required_w"],
        required_m3h=task["required_m3h"],
        selection=result["selection"],
        sensible_w=result["sensible_w"],
        scheduled_m3h=result["scheduled_m3h"],
        pairs=result["pairs"],
        joints=result["joints"],
        straight_m=sum(v["m"] for v in ducts.values()),
        worst_pa=result["worst_pa"],
        **(dict(fan=result["fan"]) if "fan" in result else {}),
        **(dict(ventilation=result["ventilation"]) if "ventilation" in result else {}),
        **(dict(plant=result["plant"]) if "plant" in result else {}),
        ducts=ducts,
        devices=devices,
    )


def compare(previous, source, plan, receipt, order):
    original, prior, before = previous
    old, new = prior["room_layout"], plan["room_layout"]
    if new["brief"] != revised_brief(old["brief"], order):
        raise ValueError("Changed room design basis")
    affected = set()
    untouched = set()
    qty = 0
    deltas = {}
    for key, earlier in old["issued"].items():
        unit = earlier["unit"]
        circuits, ducts, nodes = members(original, unit, earlier)
        if key not in order["loads"]:
            untouched.update(circuits)
            for group, cfg in original.get("fans", {}).items():
                if not circuits.intersection(cfg["circuits"]):
                    continue
                if (
                    original["fans"][group] != source["fans"][group]
                    or prior["filter_response"][group] != plan["filter_response"][group]
                ):
                    raise ValueError("Protected fan changed " + key)
            qty += 2 * earlier["pairs"] + (2 if "ventilation" in earlier else 0)
            if (
                members(source, unit, new["issued"][key]) != (circuits, ducts, nodes)
                or new["issued"][key] != earlier
                or any(
                    original["circuits"][k] != source["circuits"][k]
                    or prior["pressure"][k] != plan["pressure"][k]
                    for k in circuits
                )
                or any(original["nodes"][k] != source["nodes"][k] for k in nodes)
                or any(prior["ducts"][k] != plan["ducts"][k] for k in ducts)
            ):
                raise ValueError("Protected room changed " + key)
            for mark in sorted(ducts | nodes):
                stable(mark, before["items"][mark], receipt["items"][mark])
            for owner in nodes & original.get("services", {}).keys():
                if original["services"][owner] != source["services"][owner]:
                    raise ValueError("Protected plant specification " + owner)
                for field, tag, record in (
                    ("pipes", "a", owner),
                    ("equipment", "target", owner),
                ):
                    for name, v in prior["services"][field].items():
                        attached = (
                            v[tag] == record
                            if field == "pipes"
                            else prior["service_design"]["selected"][name]["unit"]
                            == record
                        )
                        if attached and v != plan["services"][field].get(name):
                            raise ValueError("Protected service changed " + name)
            continue
        affected.update(circuits)
        a = snapshot(prior, before, key)
        b = snapshot(plan, receipt, key)
        cabinet = next(
            r for r in old["brief"]["units"] if r["selection"] == a["selection"]
        )
        outlet_limit = a["pairs"] * old["brief"]["terminal"]["max_m3h"]
        deltas[key] = dict(
            unit=unit,
            before=a,
            after=b,
            previous_limits=dict(
                sensible_w=a["sensible_w"],
                unit_m3h=cabinet["max_m3h"],
                ends_m3h=outlet_limit,
            ),
            previous_shortfall=dict(
                sensible_w=max(0, b["required_w"] - a["sensible_w"]),
                unit_m3h=max(0, b["required_m3h"] - cabinet["max_m3h"]),
                ends_m3h=max(0, b["required_m3h"] - outlet_limit),
            ),
        )
    if (
        set(deltas) != set(order["loads"])
        or affected & untouched
        or affected | untouched != plan["pressure"].keys()
    ):
        raise ValueError("Room change scope")
    return dict(
        schema="bsa.routed-reselection/1",
        previous_sha256=order["previous_sha256"],
        source=order["source"],
        room_changes=deltas,
        affected_circuits=sorted(affected),
        untouched_circuits=sorted(untouched),
        unchanged_terminals=qty,
    )
