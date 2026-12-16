"""Compare two native captures under a room load order, without an author dependency."""

import math
from copy import deepcopy
from parity import require, read


def same_room(before, after):
    """Allow measurement noise only on scalar observations. Compare all nested
    design records exactly, including any new service types.
    """
    return before.keys() == after.keys() and all(
        abs(after[k] - v) < 1e-5
        if type(v) in (float, int) and type(after[k]) in (float, int)
        else type(v) is type(after[k]) and v == after[k]
        for k, v in before.items()
    )


def same(mark, left, right):
    for field in ("comment", "native_class", "role", "pinned"):
        require(
            left.get(field) == right.get(field),
            "Changed protected " + field + " " + mark,
        )
    if "origin_m" in left:
        require(math.dist(left["origin_m"], right["origin_m"]) < 1e-5, "Moved " + mark)
        pts = [
            {tuple(round(x, 5) for x in p) for p in v["service_body"]["vertices_m"]}
            for v in [left, right]
        ]
        require(pts[0] == pts[1], "Changed protected family " + mark)
    else:
        require(
            abs(left["diameter_mm"] - right["diameter_mm"]) < 0.01,
            "Changed protected diameter " + mark,
        )
    for a in left["connectors"]:
        near = [
            b
            for b in right["connectors"]
            if math.dist(a["origin_m"], b["origin_m"]) < 1e-5
        ]
        require(
            len(near) == 1
            and abs(a["flow_m3h"] - near[0]["flow_m3h"]) < 0.01
            and a["direction"] == near[0]["direction"]
            and abs(a["diameter_mm"] - near[0]["diameter_mm"]) < 0.01,
            "Changed protected connection " + mark,
        )


def observed(layout, inventory, key, axes, source, spec, saved):
    row = layout[key]
    mark = row["unit"]
    require(saved.get("plant") == row.get("plant"), "Plant change snapshot " + key)
    require(
        saved.get("ventilation") == row.get("ventilation"),
        "Outdoor air snapshot " + key,
    )
    selection = source["nodes"][mark]["selection"]
    if "fan" in row:
        require(saved["fan"] == row["fan"], "Revised fan snapshot " + key)
    else:
        require(
            selection == inventory[mark]["comment"] and "fan" not in saved,
            "Cabinet comment " + key,
        )
    (product,) = [v for v in spec["units"] if v["selection"] == selection]
    required = row["load_w"] * (1 + spec["reserve_fraction"])
    minimum = max(
        spec["loads"][key]["min_m3h"],
        3600
        * row["load_w"]
        / (spec["limits"]["rho"] * spec["delta_k"] * spec["cp_j_kgk"]),
    )
    values = dict(
        load_w=row["load_w"],
        required_w=required,
        required_m3h=minimum,
        sensible_w=product["sensible_w"],
        **{
            k: row[k]
            for k in ["pairs", "joints", "scheduled_m3h", "straight_m", "worst_pa"]
        },
    )
    require(
        saved["selection"] == selection == source["nodes"][mark]["selection"]
        and all(abs(saved[n] - v) < 1e-4 for n, v in values.items()),
        "Equipment duty or selection " + key,
    )
    circuits = {k: n for k, n in source["circuits"].items() if n["unit"] == mark}
    ducts = {k: v for c in circuits.values() for k, v in c["ducts"].items()}
    devices = {tag for r in ducts.values() for tag in (r["a"], r["b"])}
    require(
        set(ducts) == saved["ducts"].keys() and devices == saved["devices"].keys(),
        "Room inventory " + key,
    )
    for tag, v in saved["devices"].items():
        unit = inventory[tag]
        require(
            v["kind"] == source["nodes"][tag]["kind"]
            and v["selection"] == unit["comment"]
            and math.dist(v["xyz"], unit["origin_m"]) < 1e-5,
            "Native device " + tag,
        )
        if v["kind"] == "terminal":
            require(
                abs(v["flow_m3h"] - unit["connectors"][0]["flow_m3h"]) < 0.01,
                "Native end " + tag,
            )
    for tag, v in saved["ducts"].items():
        run = inventory[tag]
        require(
            all(v[k] == ducts[tag][k] for k in ["a", "b"])
            and math.dist(v["start"], axes[tag][0]) < 1e-5
            and math.dist(v["end"], axes[tag][1]) < 1e-5
            and abs(v["m"] - run["length_m"]) < 1e-5
            and abs(v["mm"] - run["diameter_mm"]) < 0.01
            and all(abs(v["m3h"] - p["flow_m3h"]) < 0.01 for p in run["connectors"]),
            "Native run " + tag,
        )
    return dict(
        values,
        selection=selection,
        unit=mark,
        unit_limit=product["max_m3h"],
        runs=len(ducts),
    )


def compare(
    order, previous, changed, link, delta, designs, inventory, reports, axes, fields
):
    require(
        order.keys() == {"schema", "source", "previous_sha256", "loads"}
        and order["source"].strip()
        and order["loads"],
        "Room change fields",
    )
    specs = [read(f / "layout.json") for f in [previous, changed]]
    expected = deepcopy(specs[0])
    requested = set(order["loads"])
    for key, loads in order["loads"].items():
        require(
            key in expected["loads"] and loads != expected["loads"][key],
            "Unchanged or unknown room",
        )
        expected["loads"][key] = loads
    expected["source"] += "\n" + order["source"]
    require(
        specs[1] == expected
        and link["reselected_rooms"] == sorted(requested)
        and delta["room_changes"].keys() == requested
        and delta["previous_sha256"] == order["previous_sha256"]
        and delta["source"] == order["source"],
        "Changed order or scope",
    )
    old, new = designs
    if "controls" in old or "controls" in new:
        from check_change_effect import compare as performance

        prior = read(previous / "plan.json")["room_layout"]["issued"]
        protected = prior.keys() - requested
        require(
            old["controls"].keys() == new["controls"].keys()
            and reports[1]["annual"]["protected"] == sorted(protected)
            and all(
                old["controls"][prior[k]["unit"]] == new["controls"][prior[k]["unit"]]
                for k in protected
            ),
            "Unreleased seasonal controls",
        )
    require(
        all(
            {
                k: v
                for k, v in src.items()
                if k
                not in {"nodes", "circuits", "source", "fans", "services", "controls"}
            }
            == {
                k: v
                for k, v in old.items()
                if k
                not in {"nodes", "circuits", "source", "fans", "services", "controls"}
            }
            and src.get("fans", {}).keys() == old.get("fans", {}).keys()
            for src in designs
        ),
        "Unexpected change outside assemblies",
    )
    numbers = read(previous / "plan.json")["room_numbers"]
    require(
        numbers == read(changed / "plan.json")["room_numbers"],
        "Room identities changed",
    )

    def printed(row):
        row = [" ".join(v.split()) for v in row]
        require(
            sum(fields[i : i + len(row)] == row for i in range(len(fields))) == 1,
            "Missing load comparison " + row[0],
        )

    from check_retained_services import review

    protected_runs = review(
        old,
        new,
        requested,
        read(changed / "plan.json")["room_layout"],
        inventory,
        numbers,
        printed,
    )
    affected = set()
    unchanged = 0
    cases = {}
    for key, initial in reports[0]["layout"].items():
        after = reports[1]["layout"][key]
        root = initial["unit"]
        units = {root}
        for kind in ("intake", "extract") if "ventilation" in initial else ():
            side = initial["ventilation"][kind]
            tag = side["fan"]
            units.add(side["unit"])
            require(
                after["ventilation"][kind]["unit"] == side["unit"]
                and after["ventilation"][kind]["fan"] == tag
                and (key in requested or old["fans"][tag] == new["fans"][tag]),
                "Changed outdoor assignment " + key,
            )
        circuits = {k for k, r in old["circuits"].items() if r["unit"] in units}
        require(
            after["unit"] == root
            and {k for k, r in new["circuits"].items() if r["unit"] in units}
            == circuits,
            "Changed circuit identity",
        )
        if "fan" in initial:
            tag = initial["fan"]["mark"]
            require(
                after["fan"]["mark"] == tag
                and (key in requested or old["fans"][tag] == new["fans"][tag]),
                "Reassigned room fan " + key,
            )
        if key not in requested:
            require(
                same_room(initial, after)
                and all(
                    old.get("services", {}).get(unit)
                    == new.get("services", {}).get(unit)
                    for unit in units
                ),
                "Protected room change " + key,
            )
            unchanged += 2 * initial["pairs"] + (2 if "ventilation" in initial else 0)
            for kind, g in (
                pair
                for unit in units
                for pair in old.get("services", {}).get(unit, {}).items()
            ):
                for name in [
                    g["target"],
                    *[
                        g[k]["mark"]
                        for k in (("C",) if kind == "drain" else ("L", "G"))
                    ],
                ]:
                    same(name, inventory[0][name], inventory[1][name])
            for c in circuits:
                require(
                    old["circuits"][c] == new["circuits"][c]
                    and abs(reports[0]["losses_pa"][c] - reports[1]["losses_pa"][c])
                    < 1e-5,
                    "Circuit change " + c,
                )
                for mark, r in old["circuits"][c]["ducts"].items():
                    require(
                        all(
                            math.dist(a, b) < 1e-5
                            for a, b in zip(axes[0][mark], axes[1][mark])
                        ),
                        "Moved protected run",
                    )
                    for tag in (mark, r["a"], r["b"]):
                        require(
                            old["nodes"].get(tag) == new["nodes"].get(tag),
                            "Protected design " + tag,
                        )
                        same(tag, inventory[0][tag], inventory[1][tag])
            continue
        affected.update(circuits)
        info = delta["room_changes"][key]
        require(info["unit"] == root, "Changed unit identity")
        results = []
        number = numbers[key]

        for i, (label, stage) in enumerate([("Prior", "before"), ("Issued", "after")]):
            v = observed(
                reports[i]["layout"],
                inventory[i],
                key,
                axes[i],
                designs[i],
                specs[i],
                info[stage],
            )
            results.append(v)
            if fan := reports[i]["layout"][key].get("fan"):
                printed(
                    [
                        number,
                        label,
                        fan["mark"],
                        fan["selected"],
                        f"{fan['clean_pa']:.2f}",
                        f"{fan['loaded_pa']:.2f}",
                        f"{fan['loaded_w']:.2f}",
                        f"{fan['retained_fraction']:.3%}",
                    ]
                )
            printed(
                [
                    number,
                    label,
                    root,
                    v["selection"],
                    f"{v['load_w']:.1f}",
                    f"{v['sensible_w']:.1f}",
                    str(v["pairs"]),
                    f"{v['scheduled_m3h']:.1f}",
                ]
            )
            printed(
                [
                    number,
                    label,
                    root,
                    str(v["runs"]),
                    f"{v['straight_m']:.3f}",
                    str(v["joints"]),
                    f"{v['worst_pa']:.2f}",
                ]
            )
        a, b = results
        bases = dict(
            sensible_w=a["sensible_w"],
            unit_m3h=a["unit_limit"],
            ends_m3h=a["pairs"] * specs[0]["terminal"]["max_m3h"],
        )
        gaps = {
            k: max(
                0, b["required_w" if k == "sensible_w" else "required_m3h"] - old_value
            )
            for k, old_value in bases.items()
        }
        require(
            info["previous_limits"] == bases
            and all(
                abs(info["previous_shortfall"][k] - v) < 0.0001 for k, v in gaps.items()
            ),
            "Prior limits or required change",
        )
        printed([number, root, *[f"{g:.1f}" for g in gaps.values()]])
        cases[key] = dict(before=a, after=b, previous_shortfall=gaps)
    require(
        link["affected_circuits"] == sorted(affected) == delta["affected_circuits"]
        and delta["untouched_circuits"] == sorted(old["circuits"].keys() - affected)
        and unchanged == link["unchanged_terminals"] == delta["unchanged_terminals"],
        "Incomplete change comparison",
    )
    return dict(
        room_changes=cases,
        **(
            dict(
                annual_change=performance(
                    previous, changed, requested, delta=delta, link=link, fields=fields
                )
            )
            if "controls" in old or "controls" in new
            else {}
        ),
        **(dict(retained_services=protected_runs) if protected_runs else {}),
        unchanged_terminals=unchanged,
        affected_circuits=sorted(affected),
    )
