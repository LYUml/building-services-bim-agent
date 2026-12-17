"""Read-only comparison of two separately reopened routed air issues and a retained order."""

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path

from pypdf import PdfReader

import check_routed_air
from parity import require, read, sha


def difference(a, b):
    return [x - y for x, y in zip(a, b, strict=True)]


def spools(source, elements):
    """Read the two actual end points by physical neighbour, independent of API order."""
    result = {}
    for circuit in source["circuits"].values():
        for mark, link in circuit["ducts"].items():
            row = elements[mark]
            require(len(row["connectors"]) == 2, "Spool ends " + mark)
            pair = []
            for side in ("a", "b"):
                owner = elements[link[side]]
                ends = [
                    p["origin_m"]
                    for p in row["connectors"]
                    if any(
                        r["owner_unique_id"] == owner["unique_id"]
                        and r["api_connected_to"]
                        and r["reciprocal_reference"]
                        for r in p["references"]
                    )
                ]
                require(
                    len(ends) == 1, "Physical connection " + mark + " to " + link[side]
                )
                pair.append(ends[0])
            require(math.dist(*pair) > 0, "Zero length " + mark)
            result[mark] = pair
    return result


def check_axes(source, pairs, steps):
    checked = 0
    for circuit in source["circuits"].values():
        for key, link in circuit["ducts"].items():
            a, b = pairs[0][key]
            u, v = pairs[1][key]
            for face, step in (("a", difference(u, a)), ("b", difference(v, b))):
                require(
                    math.dist(step, steps[link[face]]) < 1e-5,
                    "Changed connector offset " + key,
                )
            old = [q / math.dist(b, a) for q in difference(b, a)]
            new = [q / math.dist(v, u) for q in difference(v, u)]
            require(math.dist(old, new) < 1e-5, "Reversed or tilted spool " + key)
            checked += 1
    return checked


def immutable(source):
    def omit(row, *names):
        return {k: v for k, v in row.items() if k not in names}

    return dict(
        conditions=omit(source, "nodes", "circuits"),
        devices={
            k: omit(
                n,
                "xyz",
                "duty_m3h",
                "label",
                *(["loss_pa"] if "loss_curve" in n else []),
            )
            if n["kind"] == "terminal"
            else omit(n, "xyz")
            if n["kind"] == "joint"
            else n
            for k, n in source["nodes"].items()
        },
        circuits={
            k: dict(
                omit(c, "ducts"),
                ducts={mark: omit(d, "start", "end") for mark, d in c["ducts"].items()},
            )
            for k, c in source["circuits"].items()
        },
    )


def check_returns(old, new, devices, requests, fixed, automatic, fields, numbers=None):
    """Recover the common flow multiplier from conservation, independent of active-set selection."""
    groups = defaultdict(list)
    for m, (unit, system) in devices.items():
        if system == "E" and m not in fixed and "duty_m3h" not in requests.get(m, {}):
            groups[unit, old["nodes"][m]["room"]].append(m)
    require(
        set(automatic) <= {m for ends in groups.values() for m in ends},
        "Automatic return scope",
    )
    for (unit, room), ends in groups.items():
        if not automatic.keys() & set(ends):
            continue
        target = math.fsum(new["nodes"][m]["duty_m3h"] for m in ends)
        curves = {m: old["nodes"][m].get("loss_curve", {}) for m in ends}
        bounds = {
            m: (v["points"][0][0], v["points"][-1][0]) if v else (0, math.inf)
            for m, v in curves.items()
        }

        def projected(mark, factor):
            lo, hi = bounds[mark]
            return max(lo, min(hi, old["nodes"][mark]["duty_m3h"] * factor))

        lo, hi = 0, max(target / old["nodes"][m]["duty_m3h"] for m in ends)
        for _ in range(80):
            mid = (lo + hi) / 2
            if math.fsum(projected(m, mid) for m in ends) < target:
                lo = mid
            else:
                hi = mid
        for m in ends:
            expected = projected(m, mid)
            duty = new["nodes"][m]["duty_m3h"]
            lower, upper = bounds[m]
            require(
                lower <= duty <= upper and abs(expected - duty) < 0.1000001,
                "Proportional return " + m,
            )
            if m not in automatic:
                continue
            row = automatic[m]
            bound = "minimum" if duty == lower else "maximum" if duty == upper else None
            basis = curves[m].get("basis", "unverified")
            require(
                (row["unit"], row["room"]) == (unit, room)
                and row["bound"] == bound
                and abs(expected + row["rounding_m3h"] - duty) < 1e-7
                and row["basis"] == "proportional"
                and row["curve_basis"] == basis,
                "Allocation evidence " + m,
            )
            expected_row = [
                m,
                unit,
                numbers[room] if numbers else room,
                f"{row['before_m3h']:.1f}",
                f"{duty:.1f}",
                basis,
                bound or "-",
            ]
            require(
                sum(
                    fields[i : i + 7] == expected_row
                    for i, t in enumerate(fields)
                    if t == m
                )
                == 1,
                "Printed return allocation " + m,
            )


def check_lowering(old, order, comparison, captures, fields, numbers, clearances):
    """Infer each rigid displacement from native equipment and the resulting clearances."""
    permitted = order.get("max_drop_m", {})
    records = comparison.get("lowering", {})
    require(records.keys() <= permitted.keys(), "Unauthorized equipment travel")
    shifts = {}
    for name, cap in permitted.items():
        circuits = {k: c for k, c in old["circuits"].items() if c["unit"] == name}
        links = {m: r for c in circuits.values() for m, r in c["ducts"].items()}
        devices = {r[side] for r in links.values() for side in ("a", "b")}
        marks = devices | links.keys()
        require(
            type(cap) in (int, float)
            and math.isfinite(cap)
            and cap > 0
            and {v["system"] for v in circuits.values()} == {"S", "E"}
            and name not in old.get("services", {})
            and not devices.intersection(order.get("fixed_joints", []))
            and len({old["nodes"][m]["floor"] for m in devices}) == 1
            and all(
                old["nodes"][m]["kind"] in ("AHU", "joint", "terminal")
                and "xyz" not in order["terminals"].get(m, {})
                for m in devices
            )
            and all(
                b[m].get("pinned") is False and not b[m].get("grouped")
                for b in captures
                for m in marks
            )
            and all(
                abs(b[m]["axis_m"][0][2] - b[m]["axis_m"][1][2]) < 1e-6
                for b in captures
                for m in links
            ),
            "Protected lowering assembly " + name,
        )
        a, b = [v[name]["origin_m"] for v in captures]
        drop = a[2] - b[2]
        gaps = {
            (room, m): g
            for room in order["ceiling_reserves"]
            for m, g in clearances[room].items()
            if m in marks
        }
        require(gaps, "No service in changed exclusion for " + name)
        lowest = min(gaps.values())
        required = old["clearance"]["clearance_m"]
        need = required - (lowest - drop)
        if name not in records:
            require(abs(drop) < 1e-6 and need <= 1e-6, "Unrecorded lowering " + name)
            continue
        row = records[name]
        room = row["room"]
        mark = row["mark"]
        require(
            abs(gaps[room, mark] - lowest) < 1e-6
            and row["devices"] == sorted(devices)
            and row["ducts"] == sorted(links)
            and row["circuits"] == sorted(circuits)
            and need > 0
            and 0 < drop <= cap + 1e-7
            and abs(drop - round(drop, 3)) < 1e-7
            and -1e-7 <= drop - need < 0.0010001,
            "Minimum assembly travel " + name,
        )
        values = (lowest - drop, required, drop, cap, lowest)
        keys = ("before_m", "required_m", "drop_m", "maximum_m", "after_m")
        require(
            all(abs(row[k] - v) < 1e-6 for k, v in zip(keys, values, strict=True)),
            "Clearance calculation " + name,
        )
        table = [name, numbers[room], mark, *[f"{v * 1000:.1f}" for v in values]]
        require(
            sum(fields[i : i + 8] == table for i in range(len(fields) - 7)) == 1,
            "Printed lowering " + name,
        )
        shifts.update(dict.fromkeys(devices, row["drop_m"]))
    return shifts


def compare_values(
    old,
    new,
    order,
    comparison,
    inventory,
    fields,
    numbers=None,
    surveyed=None,
    clearances=None,
):
    ceilings = order.get("ceiling_reserves", {})
    expected = dict(old)
    shifts = check_lowering(
        old, order, comparison, inventory, fields, numbers, clearances
    )
    expected["nodes"] = dict(old["nodes"])
    for tag, distance in shifts.items():
        n = old["nodes"][tag]
        x, y, z = n["xyz"]
        expected["nodes"][tag] = dict(n, xyz=[x, y, z - distance])
    if ceilings:
        expected["ceiling_reserves"] = old.get("ceiling_reserves", {}) | ceilings
    changes = comparison.get("ceiling_changes", {})
    require(ceilings.keys() == changes.keys(), "Ceiling record")
    for room, entry in ceilings.items():
        baseline = old.get("ceiling_reserves", {}).get(room)
        inferred = baseline is None and room in (surveyed or {})
        if inferred:
            baseline = {k: surveyed[room][k] for k in ("soffit_m", "depth_m", "basis")}
        before = changes[room]["before"]
        require(
            entry != baseline
            and (baseline is None) == (before is None)
            and all(
                abs(before[k] - x) < 1e-6
                if inferred and k in ("soffit_m", "depth_m")
                else before[k] == x
                for k, x in (baseline or {}).items()
            )
            and all(changes[room]["after"][k] == x for k, x in entry.items()),
            "Ceiling instruction " + room,
        )
    require(
        immutable(expected) == immutable(new),
        "Changed device, circuit or project conditions",
    )
    requests = order["terminals"]
    locked = order.get("fixed_joints", [])
    fixed_returns = order.get("fixed_returns", [])
    terminal_ids = {k for k, n in old["nodes"].items() if n["kind"] == "terminal"}
    require(
        (requests or ceilings)
        and requests.keys() <= terminal_ids
        and order["preserve_room_balance"] is True,
        "Change scope",
    )
    require(all(old["nodes"][k]["kind"] == "joint" for k in locked), "Protected joints")
    require(
        comparison["requested"] == requests
        and comparison.get("fixed_joints", []) == locked
        and comparison.get("fixed_returns", []) == fixed_returns,
        "Change record",
    )
    devices = {}
    for c in old["circuits"].values():
        for d in c["ducts"].values():
            for name in (d["a"], d["b"]):
                if name in terminal_ids:
                    devices[name] = (c["unit"], c["system"])
    moves = comparison.get("moved_joints", {})
    require(
        len(set(fixed_returns)) == len(fixed_returns)
        and all(
            m in devices
            and devices[m][1] == "E"
            and "duty_m3h" not in requests.get(m, {})
            for m in fixed_returns
        ),
        "Protected return duties",
    )
    automatic = comparison["automatic_returns"]
    steps = {}
    travel = {}
    balanced = set()
    rooms = defaultdict(float)
    for name, n in old["nodes"].items():
        a, b = [v[name]["origin_m"] for v in inventory]
        steps[name] = step = difference(b, a)
        nxt = new["nodes"][name]
        if n["kind"] == "terminal":
            edit = requests.get(name, {})
            require(
                math.dist(b, edit.get("xyz", expected["nodes"][name]["xyz"])) < 1e-5
                and math.dist(step, difference(nxt["label"], n["label"])) < 1e-5,
                "Terminal motion " + name,
            )
            unit, system = devices[name]
            q0, q1 = n["duty_m3h"], nxt["duty_m3h"]
            if "duty_m3h" in edit:
                require(q1 == edit["duty_m3h"], "Changed flow " + name)
            elif abs(q1 - q0) > 1e-7:
                require(
                    system == "E"
                    and name not in fixed_returns
                    and name in automatic
                    and automatic[name]["before_m3h"] == q0
                    and automatic[name]["after_m3h"] == q1,
                    "Undeclared flow change " + name,
                )
                balanced.add(name)
            if system == "X":
                require(q1 == q0, "Extract flow " + name)
            else:
                rooms[unit, n["room"]] += (q1 - q0) * (1 if system == "S" else -1)
        elif n["kind"] == "joint" and name not in locked and math.hypot(*step) > 1e-6:
            row = moves.get(name)
            links = sorted(
                k
                for c in old["circuits"].values()
                for k, r in c["ducts"].items()
                if name in (r["a"], r["b"])
            )
            require(
                row
                and row["ducts"] == links
                and math.dist(a, row["before"]) < 1e-5
                and math.dist(b, row["after"]) < 1e-5
                and abs(step[2] + shifts.get(name, 0)) < 1e-6,
                "Joint record " + name,
            )
            dx, dy = [1000 * x for x in step[:2]]
            length = 1000 * math.hypot(*step)
            travel[name] = length
            matches = [
                fields[i + 2 : i + 5]
                for i in range(len(fields) - 4)
                if fields[i : i + 2] == [name, str(len(links))]
            ]
            require(
                len(matches) == 1
                and all(
                    abs(float(cell) - val) <= 0.051
                    for cell, val in zip(matches[0], (dx, dy, length), strict=True)
                ),
                "Printed displacement " + name,
            )
        else:
            require(
                math.dist(step, [0, 0, -shifts.get(name, 0)]) < 1e-6,
                "Unexpected equipment motion " + name,
            )
    require(
        travel.keys() == moves.keys() and balanced == automatic.keys(),
        "Movement register",
    )
    require(all(abs(x) < 1e-6 for x in rooms.values()), "Zone transfer changed")
    if comparison.get("return_method") == "bounded_proportional":
        check_returns(
            old, new, devices, requests, fixed_returns, automatic, fields, numbers
        )
    count = check_axes(old, [spools(old, v) for v in inventory], steps)
    return dict(
        duct_axes=count,
        travel_mm=travel,
        **(dict(lowered_mm={k: 1000 * v for k, v in shifts.items()}) if shifts else {}),
        automatic_returns=sorted(balanced),
        room_balances=len(rooms),
    )


def verify(
    model,
    order,
    previous,
    first_capture,
    changed,
    last_capture,
    *,
    weather=None,
    published_sha256=(None, None),
):
    ref = read(order)
    reselected = ref["schema"] == "bsa.routed-load-change/1"
    token = sha(previous / "routed-issue.json")
    link = read(changed / "routed-issue.json")["revision"]
    detail = read(changed / "revision.json")
    if not reselected:
        require(
            read(previous / "routed-issue.json").get("layout_sha256")
            == read(changed / "routed-issue.json").get("layout_sha256"),
            "Layout constraints changed",
        )
        require(
            link["automatic_returns"] == detail["automatic_returns"]
            and link.get("lowering", {})
            == detail.get("lowering", {})
            == read(changed / "plan.json").get("lowering", {})
            and link.get("ceiling_changes", {}) == detail.get("ceiling_changes", {})
            and link.get("fixed_returns", []) == ref.get("fixed_returns", [])
            and link.get("return_method") == detail.get("return_method")
            and link.get("return_method") in (None, "bounded_proportional"),
            "Return allocation receipt",
        )
    require(
        ref["previous_sha256"] == token == link["previous_sha256"]
        and sha(order) == sha(changed / "change.json") == link["order_sha256"]
        and sha(changed / "revision.json") == link["comparison_sha256"],
        "Order and prior issue binding",
    )
    designs = []
    inventory = []
    reports = []
    for (folder, capture), receipt in zip(
        ((previous, first_capture), (changed, last_capture)),
        published_sha256,
        strict=True,
    ):
        design = folder / "design.json"
        clearances = {}
        reports.append(
            check_routed_air.verify(
                model,
                design,
                folder,
                capture,
                clearances=clearances,
                weather=weather,
                published_sha256=receipt,
            )
        )
        designs.append(read(design))
        inventory.append(
            {v["mark"]: v for v in read(capture / "services.json")["elements"]}
        )
    fields = [
        " ".join(row.split())
        for page in PdfReader(check_routed_air.report_path(changed)).pages
        for row in page.extract_text().splitlines()
    ]
    require(
        reports[0].get("ceiling_surfaces") == reports[1].get("ceiling_surfaces"),
        "IFC ceiling changed",
    )
    require(
        reports[0].get("wall_openings", {}).get("leaves")
        == reports[1].get("wall_openings", {}).get("leaves"),
        "Paired wall openings changed",
    )
    require(
        designs[0].get("exterior") == designs[1].get("exterior"),
        "Outdoor exposure assumptions changed",
    )
    if reselected:
        import check_room_reselection

        axes = [
            spools(src, native) for src, native in zip(designs, inventory, strict=True)
        ]
        result = check_room_reselection.compare(
            ref,
            previous,
            changed,
            link,
            detail,
            designs,
            inventory,
            reports,
            axes,
            fields,
        )
    else:
        result = compare_values(
            *designs,
            ref,
            read(changed / "revision.json"),
            inventory,
            fields,
            read(changed / "plan.json")["room_numbers"],
            reports[0].get("ceiling_surfaces"),
            clearances,
        )
    import check_outlet_plan

    coverage = check_outlet_plan.change(
        [read(f / "plan.json") for f in (previous, changed)],
        ref.get("loads", {}),
        link,
        detail,
        fields,
    )
    if coverage is not None:
        result["supply_coverage_change"] = coverage
    return dict(
        **result,
        **(
            dict(ceiling_reserves=reports[1]["ceiling_reserves"])
            if "ceiling_reserves" in reports[1]
            else {}
        ),
        flows=[r["flows"] for r in reports],
        **(
            dict(drain_sections=[r.get("drain_sections") for r in reports])
            if any("drain_sections" in r for r in reports)
            else {}
        ),
        **(
            dict(air_schematics=[r.get("air_schematics") for r in reports])
            if any("air_schematics" in r for r in reports)
            else {}
        ),
        **(
            dict(full_split_review=[r.get("full_split_review") for r in reports])
            if any("full_split_review" in r for r in reports)
            else {}
        ),
        **(
            dict(annual=[r["annual"] for r in reports])
            if "annual" in reports[0]
            else {}
        ),
        **(
            dict(exterior=[r["exterior"] for r in reports])
            if "exterior" in reports[0]
            else {}
        ),
        **(
            dict(layouts=[r["layout"] for r in reports])
            if "layout" in reports[0]
            else {}
        ),
        **(
            dict(terminal_tables=[r.get("terminal_table") for r in reports])
            if any("terminal_table" in r for r in reports)
            else {}
        ),
        **(
            dict(wall_openings=reports[1]["wall_openings"])
            if "wall_openings" in reports[1]
            else {}
        ),
        losses_pa=[r["losses_pa"] for r in reports],
        **(
            dict(filter_response=[r.get("filter_response") for r in reports])
            if any("filter_response" in r for r in reports)
            else {}
        ),
        field_verified=False,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "model",
        "order",
        "previous",
        "first_capture",
        "changed",
        "last_capture",
    ):
        parser.add_argument(name, type=Path)
    parser.add_argument("--weather", type=Path)
    print(json.dumps(verify(**vars(parser.parse_args())), indent=2, allow_nan=False))
